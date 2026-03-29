"""
tests/integration/test_latency_profile.py
MOD-13: Stage-by-stage latency profiling tests.

Each test measures exactly one pipeline stage and asserts it meets its
per-stage target from the MOD-13 spec:

  Stage                      Target    Hard Limit
  ─────────────────────────  ───────   ──────────
  VAD per 30ms chunk          < 1ms       5ms
  Audio dispatch to ASR       < 50ms    100ms
  ASR (5s audio chunk)       < 500ms   1000ms
  LLM Time-to-First-Token    < 200ms    500ms
  WebSocket round-trip        < 10ms     30ms

Run against live services:
    pytest tests/integration/test_latency_profile.py -v

Skip a stage if its service is not running (auto-skip via marks).
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import pytest

# Ensure project-level conftest fixtures are importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from conftest import (
    ASR_WS,
    LLM_HTTP,
    ORCHESTRATOR_HTTP,
    ORCHESTRATOR_WS,
    pcm16_chunks,
)

# ── Optional heavyweight imports (skip tests gracefully if absent) ────────────
try:
    import websockets  # type: ignore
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


# ── Markers ───────────────────────────────────────────────────────────────────
requires_numpy      = pytest.mark.skipif(not HAS_NUMPY,      reason="numpy not installed")
requires_websockets = pytest.mark.skipif(not HAS_WEBSOCKETS, reason="websockets not installed")
requires_httpx      = pytest.mark.skipif(not HAS_HTTPX,      reason="httpx not installed")


# ── Internal helper ───────────────────────────────────────────────────────────

async def _probe_ws(url: str) -> None:
    """Open a WebSocket connection and close it immediately (liveness probe)."""
    async with websockets.connect(url, open_timeout=2):
        pass


# ──────────────────────────────────────────────────────────────────────────────
# AC1 — VAD processes a 30ms chunk in < 1ms (avg across 100 runs)
# ──────────────────────────────────────────────────────────────────────────────

@requires_numpy
@pytest.mark.asyncio
async def test_vad_latency():
    """
    AC1: Silero VAD must process a 30ms chunk (480 samples @ 16kHz) in < 1ms
    averaged over 100 consecutive runs.  Hard limit per run: 5ms.
    """
    try:
        orchestrator_path = Path(__file__).parent.parent.parent / "services" / "orchestrator"
        sys.path.insert(0, str(orchestrator_path))
        import importlib
        vad_module = importlib.import_module("vad.silero_vad")
        SileroVAD  = vad_module.SileroVAD
    except Exception as exc:
        pytest.skip(f"SileroVAD not importable: {exc}")

    vad = SileroVAD()
    chunk_30ms = (np.zeros(480, dtype=np.int16)).tobytes()  # 30ms silence @ 16kHz

    times: list[float] = []
    for _ in range(100):
        t0 = time.perf_counter()
        vad.process_chunk(chunk_30ms)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        times.append(elapsed_ms)
        assert elapsed_ms < 5.0, f"VAD single-run hard limit exceeded: {elapsed_ms:.2f}ms"

    avg_ms = sum(times) / len(times)
    max_ms = max(times)
    p95_ms = sorted(times)[94]

    print(f"\n[VAD] avg={avg_ms:.3f}ms  p95={p95_ms:.3f}ms  max={max_ms:.3f}ms  (100 runs)")
    assert avg_ms < 1.0, f"VAD avg latency {avg_ms:.3f}ms exceeds 1ms target (AC1)"


# ──────────────────────────────────────────────────────────────────────────────
# AC2 — ASR returns FINAL for 5s audio in < 500ms
# ──────────────────────────────────────────────────────────────────────────────

@requires_websockets
@pytest.mark.asyncio
async def test_asr_latency(sample_speech_bytes):
    """
    AC2: Parakeet ASR must emit a FINAL message within 500ms of sending a
    5-second audio clip over the IC-02 WebSocket.
    """
    try:
        await asyncio.wait_for(_probe_ws(ASR_WS), timeout=2.0)
    except Exception:
        pytest.skip("Parakeet ASR not running on :9000")

    t0 = time.perf_counter()

    async with websockets.connect(ASR_WS, open_timeout=3) as ws:
        await ws.send(json.dumps({
            "type": "START_STREAM",
            "sample_rate": 16000,
            "channels": 1,
        }))

        for chunk in pcm16_chunks(sample_speech_bytes, 800):
            await ws.send(chunk)

        await ws.send(json.dumps({"type": "END_STREAM"}))

        async for raw in ws:
            msg = json.loads(raw)
            if msg.get("type") == "FINAL":
                elapsed_ms = (time.perf_counter() - t0) * 1000
                text_snippet = msg.get("text", "")[:60]
                print(f"\n[ASR] latency={elapsed_ms:.1f}ms  text='{text_snippet}'")
                assert elapsed_ms < 500, (
                    f"ASR latency {elapsed_ms:.1f}ms exceeds 500ms target (AC2)"
                )
                return

    pytest.fail("Parakeet ASR did not emit a FINAL message")


# ──────────────────────────────────────────────────────────────────────────────
# AC3 — LLM Time-to-First-Token < 200ms
# ──────────────────────────────────────────────────────────────────────────────

@requires_httpx
@pytest.mark.asyncio
async def test_llm_ttft():
    """
    AC3: vLLM must deliver the first SSE token within 200ms of receiving the
    request.  Hard limit: 500ms.
    """
    try:
        async with httpx.AsyncClient(timeout=5.0) as probe:
            resp = await probe.get("http://localhost:8001/v1/models")
        if resp.status_code != 200:
            pytest.skip("vLLM not running on :8001")
    except Exception:
        pytest.skip("vLLM not running on :8001")

    payload = {
        "model": "qwen3-8b",
        "stream": True,
        "max_tokens": 128,
        "temperature": 0.3,
        "messages": [
            {"role": "user", "content": "List 3 bullet points about binary search trees."},
        ],
    }

    first_token_ms: float | None = None
    t0 = time.perf_counter()

    async with httpx.AsyncClient(timeout=30.0) as client:
        async with client.stream("POST", LLM_HTTP, json=payload) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: ") and first_token_ms is None:
                    payload_str = line[len("data: "):]
                    if payload_str.strip() == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(payload_str)
                        delta_content = (
                            chunk.get("choices", [{}])[0]
                            .get("delta", {})
                            .get("content", "")
                        )
                        if delta_content:
                            first_token_ms = (time.perf_counter() - t0) * 1000
                            break
                    except json.JSONDecodeError:
                        pass

    assert first_token_ms is not None, "No token received from LLM"
    print(f"\n[LLM] TTFT={first_token_ms:.1f}ms")
    assert first_token_ms < 500, f"LLM TTFT {first_token_ms:.1f}ms exceeds 500ms hard limit"
    assert first_token_ms < 200, f"LLM TTFT {first_token_ms:.1f}ms exceeds 200ms target (AC3)"


# ──────────────────────────────────────────────────────────────────────────────
# WebSocket round-trip latency (IC-01 transport)
# ──────────────────────────────────────────────────────────────────────────────

@requires_websockets
@pytest.mark.asyncio
async def test_orchestrator_ws_roundtrip():
    """
    WebSocket PING→STATUS round-trip on :8000/ws must complete in < 10ms.
    Tests IC-01 transport overhead only (no pipeline processing).
    """
    try:
        await asyncio.wait_for(_probe_ws(ORCHESTRATOR_WS), timeout=2.0)
    except Exception:
        pytest.skip("Orchestrator not running on :8000")

    samples: list[float] = []

    async with websockets.connect(ORCHESTRATOR_WS, open_timeout=3) as ws:
        # Consume the initial STATUS message
        await asyncio.wait_for(ws.recv(), timeout=3.0)

        for _ in range(10):
            t0 = time.perf_counter()
            await ws.send(json.dumps({"type": "PING"}))
            # Server returns a message (PONG or ignores — we measure any reply)
            try:
                await asyncio.wait_for(ws.recv(), timeout=1.0)
            except asyncio.TimeoutError:
                pass  # Some servers don't PONG; still measure send latency
            samples.append((time.perf_counter() - t0) * 1000)

    median_ms = sorted(samples)[len(samples) // 2]
    max_ms    = max(samples)
    print(f"\n[WS] median={median_ms:.2f}ms  max={max_ms:.2f}ms  (10 pings)")
    assert median_ms < 10.0, f"WS round-trip median {median_ms:.2f}ms exceeds 10ms target"


# ──────────────────────────────────────────────────────────────────────────────
# Orchestrator /health smoke test
# ──────────────────────────────────────────────────────────────────────────────

@requires_httpx
@pytest.mark.asyncio
async def test_orchestrator_health():
    """Orchestrator /health returns 200 with expected metadata fields."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{ORCHESTRATOR_HTTP}/health")
    except Exception:
        pytest.skip("Orchestrator not running on :8000")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "version" in body
    print(f"\n[Health] {body}")
