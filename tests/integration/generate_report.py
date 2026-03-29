#!/usr/bin/env python3
"""
tests/integration/generate_report.py
MOD-13: Run all latency tests and write a structured LATENCY_REPORT.md.

Usage:
    # From repo root
    python tests/integration/generate_report.py

    # Or via pytest directly (collects measurements and calls this at the end)
    pytest tests/integration/ -v --tb=short 2>&1 | tee tests/pytest_output.txt
    python tests/integration/generate_report.py --from-output tests/pytest_output.txt

Outputs:
    tests/LATENCY_REPORT.md
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ── Add project root to path ──────────────────────────────────────────────────
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "services" / "orchestrator"))

from conftest import (
    ASR_WS,
    LLM_HTTP,
    ORCHESTRATOR_HTTP,
    ORCHESTRATOR_WS,
    pcm16_chunks,
    FIXTURES,
)

# ── Optional imports ──────────────────────────────────────────────────────────
try:
    import websockets
    HAS_WEBSOCKETS = True
except ImportError:
    HAS_WEBSOCKETS = False

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False


# ──────────────────────────────────────────────────────────────────────────────
# Individual measurement functions
# ──────────────────────────────────────────────────────────────────────────────

def measure_vad() -> dict[str, Any]:
    """Measure Silero VAD latency (100 runs of a 30ms silence chunk)."""
    if not HAS_NUMPY:
        return {"skipped": True, "reason": "numpy not installed"}
    try:
        import importlib
        vad_module = importlib.import_module("vad.silero_vad")
        vad = vad_module.SileroVAD()
    except Exception as exc:
        return {"skipped": True, "reason": str(exc)}

    chunk = (np.zeros(480, dtype=np.int16)).tobytes()
    times: list[float] = []
    for _ in range(100):
        t0 = time.perf_counter()
        vad.process_chunk(chunk)
        times.append((time.perf_counter() - t0) * 1000)

    sorted_t = sorted(times)
    return {
        "skipped": False,
        "avg_ms": round(sum(times) / len(times), 3),
        "p50_ms": round(sorted_t[49], 3),
        "p95_ms": round(sorted_t[94], 3),
        "max_ms": round(sorted_t[-1], 3),
        "target_ms": 1.0,
        "pass": sum(times) / len(times) < 1.0,
    }


async def measure_asr() -> dict[str, Any]:
    """Measure Parakeet ASR latency for a 5-second audio clip."""
    if not HAS_WEBSOCKETS:
        return {"skipped": True, "reason": "websockets not installed"}

    wav_path = FIXTURES / "sample_speech_5s.wav"
    if not wav_path.exists():
        return {"skipped": True, "reason": "sample_speech_5s.wav not found — run generate_fixtures.py"}

    import wave
    with wave.open(str(wav_path), "rb") as f:
        pcm_bytes = f.readframes(f.getnframes())

    try:
        async with websockets.connect(ASR_WS, open_timeout=3) as ws:
            await ws.send(json.dumps({"type": "START_STREAM", "sample_rate": 16000, "channels": 1}))
            t0 = time.perf_counter()
            for chunk in pcm16_chunks(pcm_bytes, 800):
                await ws.send(chunk)
            await ws.send(json.dumps({"type": "END_STREAM"}))
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("type") == "FINAL":
                    elapsed = (time.perf_counter() - t0) * 1000
                    return {
                        "skipped": False,
                        "latency_ms": round(elapsed, 1),
                        "transcript_snippet": msg.get("text", "")[:60],
                        "target_ms": 500.0,
                        "pass": elapsed < 500.0,
                    }
    except Exception as exc:
        return {"skipped": True, "reason": f"ASR not reachable: {exc}"}

    return {"skipped": True, "reason": "No FINAL message received"}


async def measure_llm_ttft() -> dict[str, Any]:
    """Measure vLLM time-to-first-token."""
    if not HAS_HTTPX:
        return {"skipped": True, "reason": "httpx not installed"}

    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            r = await c.get("http://localhost:8001/v1/models")
        if r.status_code != 200:
            return {"skipped": True, "reason": "vLLM not running on :8001"}
    except Exception as exc:
        return {"skipped": True, "reason": f"vLLM not reachable: {exc}"}

    payload = {
        "model": "qwen3-8b",
        "stream": True,
        "max_tokens": 128,
        "temperature": 0.3,
        "messages": [
            {"role": "user", "content": "List 3 bullet points about binary search."}
        ],
    }

    first_token_ms: float | None = None
    t0 = time.perf_counter()

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            async with client.stream("POST", LLM_HTTP, json=payload) as resp:
                async for line in resp.aiter_lines():
                    if line.startswith("data: ") and first_token_ms is None:
                        s = line[len("data: "):]
                        if s.strip() == "[DONE]":
                            continue
                        try:
                            chunk = json.loads(s)
                            content = (
                                chunk.get("choices", [{}])[0]
                                .get("delta", {})
                                .get("content", "")
                            )
                            if content:
                                first_token_ms = (time.perf_counter() - t0) * 1000
                                break
                        except json.JSONDecodeError:
                            pass
    except Exception as exc:
        return {"skipped": True, "reason": f"LLM stream error: {exc}"}

    if first_token_ms is None:
        return {"skipped": True, "reason": "No token received from LLM"}

    return {
        "skipped": False,
        "ttft_ms": round(first_token_ms, 1),
        "target_ms": 200.0,
        "pass": first_token_ms < 200.0,
    }


async def measure_ws_roundtrip() -> dict[str, Any]:
    """Measure WebSocket round-trip latency to orchestrator (10 pings, median)."""
    if not HAS_WEBSOCKETS:
        return {"skipped": True, "reason": "websockets not installed"}

    try:
        samples: list[float] = []
        async with websockets.connect(ORCHESTRATOR_WS, open_timeout=3) as ws:
            await asyncio.wait_for(ws.recv(), timeout=3.0)  # initial STATUS
            for _ in range(10):
                t0 = time.perf_counter()
                await ws.send(json.dumps({"type": "PING"}))
                try:
                    await asyncio.wait_for(ws.recv(), timeout=1.0)
                except asyncio.TimeoutError:
                    pass
                samples.append((time.perf_counter() - t0) * 1000)
        median_ms = sorted(samples)[len(samples) // 2]
        return {
            "skipped": False,
            "median_ms": round(median_ms, 2),
            "max_ms": round(max(samples), 2),
            "target_ms": 10.0,
            "pass": median_ms < 10.0,
        }
    except Exception as exc:
        return {"skipped": True, "reason": f"WS not reachable: {exc}"}


# ──────────────────────────────────────────────────────────────────────────────
# Report builder
# ──────────────────────────────────────────────────────────────────────────────

REPORT_TEMPLATE = """\
# 📊 GhostCopilot — Latency Report
> Module: MOD-13 Integration & Latency Testing
> Generated: {timestamp}
> Platform: {platform}

---

## Summary

| Stage | Target | Hard Limit | Measured | Result |
|-------|--------|-----------|---------|--------|
| VAD per 30ms chunk | < 1ms | 5ms | {vad_measured} | {vad_result} |
| ASR (5s audio) | < 500ms | 1000ms | {asr_measured} | {asr_result} |
| LLM Time-to-First-Token | < 200ms | 500ms | {llm_measured} | {llm_result} |
| WebSocket round-trip | < 10ms | 30ms | {ws_measured} | {ws_result} |
| **End-to-end total** | **< 500ms** | **1000ms** | {e2e_measured} | {e2e_result} |

**Overall: {overall}**

---

## Detail

### VAD (Silero Voice Activity Detection)
{vad_detail}

### ASR (Parakeet / NeMo)
{asr_detail}

### LLM (vLLM / Qwen3-8B)
{llm_detail}

### WebSocket (IC-01 Transport)
{ws_detail}

---

## Acceptance Criteria

| Criterion | Target | Status |
|-----------|--------|--------|
| AC1: VAD avg < 1ms | avg < 1.0ms | {ac1} |
| AC2: ASR < 500ms | < 500ms | {ac2} |
| AC3: LLM TTFT < 200ms | < 200ms | {ac3} |
| AC4: E2E < 1000ms | < 1000ms | {ac4} |
| AC5: Stress p95 < 1500ms, 0 disconnects | manual stress run | {ac5} |
| AC6: This report exists | file present | ✅ PASS |

---

## Notes
{notes}

---

*Auto-generated by `tests/integration/generate_report.py`*
"""


def _status(passed: bool | None) -> str:
    if passed is None:
        return "⏭ SKIP"
    return "✅ PASS" if passed else "❌ FAIL"


def _measured_or_skip(result: dict, key: str, unit: str = "ms") -> str:
    if result.get("skipped"):
        return f"skipped ({result.get('reason', '?')})"
    v = result.get(key)
    return f"{v}{unit}" if v is not None else "n/a"


async def run_and_write_report() -> None:
    import platform

    print("Running latency measurements…\n")

    vad_result  = measure_vad()
    asr_result  = await measure_asr()
    llm_result  = await measure_llm_ttft()
    ws_result   = await measure_ws_roundtrip()

    # E2E estimate: sum of ASR + LLM TTFT + WS (conservative lower bound)
    try:
        asr_ms = asr_result.get("latency_ms", 0) if not asr_result.get("skipped") else None
        llm_ms = llm_result.get("ttft_ms", 0)    if not llm_result.get("skipped") else None
        ws_ms  = ws_result.get("median_ms", 0)   if not ws_result.get("skipped") else None
        if asr_ms is not None and llm_ms is not None and ws_ms is not None:
            e2e_estimate = round(asr_ms + llm_ms + ws_ms, 1)
            e2e_pass = e2e_estimate < 1000
            e2e_measured = f"~{e2e_estimate}ms (estimated)"
        else:
            e2e_estimate = None
            e2e_pass = None
            e2e_measured = "insufficient data"
    except Exception:
        e2e_estimate = None
        e2e_pass = None
        e2e_measured = "error computing estimate"

    # ── Build detail blocks ───────────────────────────────────────────────────
    if vad_result.get("skipped"):
        vad_detail = f"Skipped: {vad_result.get('reason')}"
    else:
        vad_detail = (
            f"- avg: {vad_result['avg_ms']}ms\n"
            f"- p50: {vad_result['p50_ms']}ms\n"
            f"- p95: {vad_result['p95_ms']}ms\n"
            f"- max: {vad_result['max_ms']}ms\n"
            f"- runs: 100 × 30ms silence chunk"
        )

    if asr_result.get("skipped"):
        asr_detail = f"Skipped: {asr_result.get('reason')}"
    else:
        asr_detail = (
            f"- latency (START_STREAM → FINAL): {asr_result['latency_ms']}ms\n"
            f"- audio duration: 5 seconds\n"
            f"- transcript snippet: '{asr_result.get('transcript_snippet', '')}'"
        )

    if llm_result.get("skipped"):
        llm_detail = f"Skipped: {llm_result.get('reason')}"
    else:
        llm_detail = (
            f"- TTFT: {llm_result['ttft_ms']}ms\n"
            f"- model: qwen3-8b\n"
            f"- prompt: 'List 3 bullet points about binary search.'\n"
            f"- max_tokens: 128"
        )

    if ws_result.get("skipped"):
        ws_detail = f"Skipped: {ws_result.get('reason')}"
    else:
        ws_detail = (
            f"- median: {ws_result['median_ms']}ms\n"
            f"- max: {ws_result['max_ms']}ms\n"
            f"- samples: 10 PING frames on ws://localhost:8000/ws"
        )

    notes_lines = []
    if vad_result.get("skipped"):
        notes_lines.append("- VAD measurement skipped (service not available); install requirements and re-run.")
    if asr_result.get("skipped"):
        notes_lines.append("- ASR measurement skipped; start `docker compose up asr` and re-run.")
    if llm_result.get("skipped"):
        notes_lines.append("- LLM measurement skipped; start `bash services/llm/start_vllm.sh` and re-run.")
    if ws_result.get("skipped"):
        notes_lines.append("- WS measurement skipped; start `uvicorn services.orchestrator.main:app` and re-run.")
    if not notes_lines:
        notes_lines.append("All measurements completed successfully.")
    notes_lines.append("- AC5 (stress test) must be run separately: `pytest tests/integration/test_stress.py -v -s`")

    # ── Overall status ────────────────────────────────────────────────────────
    measured_passes = [
        r.get("pass") for r in [vad_result, asr_result, llm_result, ws_result]
        if not r.get("skipped") and r.get("pass") is not None
    ]
    if not measured_passes:
        overall = "⚠️ NO MEASUREMENTS — all services skipped"
    elif all(measured_passes):
        overall = "✅ ALL MEASURED TARGETS MET"
    else:
        overall = "❌ SOME TARGETS MISSED — see detail above"

    report = REPORT_TEMPLATE.format(
        timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        platform=platform.platform(),
        vad_measured=_measured_or_skip(vad_result, "avg_ms"),
        vad_result=_status(vad_result.get("pass") if not vad_result.get("skipped") else None),
        asr_measured=_measured_or_skip(asr_result, "latency_ms"),
        asr_result=_status(asr_result.get("pass") if not asr_result.get("skipped") else None),
        llm_measured=_measured_or_skip(llm_result, "ttft_ms"),
        llm_result=_status(llm_result.get("pass") if not llm_result.get("skipped") else None),
        ws_measured=_measured_or_skip(ws_result, "median_ms"),
        ws_result=_status(ws_result.get("pass") if not ws_result.get("skipped") else None),
        e2e_measured=e2e_measured,
        e2e_result=_status(e2e_pass),
        overall=overall,
        vad_detail=vad_detail,
        asr_detail=asr_detail,
        llm_detail=llm_detail,
        ws_detail=ws_detail,
        ac1=_status(vad_result.get("pass") if not vad_result.get("skipped") else None),
        ac2=_status(asr_result.get("pass") if not asr_result.get("skipped") else None),
        ac3=_status(llm_result.get("pass") if not llm_result.get("skipped") else None),
        ac4=_status(e2e_pass),
        ac5="⏭ Run test_stress.py separately",
        notes="\n".join(notes_lines),
    )

    report_path = ROOT / "tests" / "LATENCY_REPORT.md"
    report_path.write_text(report, encoding="utf-8")
    print(f"\n✓ Report written to: {report_path}")
    print(f"  Overall: {overall}")


if __name__ == "__main__":
    asyncio.run(run_and_write_report())
