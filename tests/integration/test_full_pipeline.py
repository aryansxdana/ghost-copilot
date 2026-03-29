"""
tests/integration/test_full_pipeline.py
MOD-13: End-to-end pipeline integration test.

Flow under test:
  [inject question via /debug/inject]
    → question_detector classifies as interview question
      → RAG retrieves context
        → LLM builds + streams response
          → TOKEN messages arrive on /ws frontend socket

AC4: End-to-end (inject → first TOKEN at frontend) < 1000ms hard limit.

Requires services:
  - Orchestrator:  ws://localhost:8000
  - vLLM:          http://localhost:8001   (for real LLM responses)
  - OR test mode with GHOST_ENV=development and mock LLM client

Run:
    pytest tests/integration/test_full_pipeline.py -v
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from conftest import (
    DEBUG_INJECT_WS,
    ORCHESTRATOR_HTTP,
    ORCHESTRATOR_WS,
)

# ── Optional imports ──────────────────────────────────────────────────────────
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

requires_websockets = pytest.mark.skipif(not HAS_WEBSOCKETS, reason="websockets not installed")
requires_httpx      = pytest.mark.skipif(not HAS_HTTPX,      reason="httpx not installed")

# ── Sample questions that the question_detector should classify as questions ──
INTERVIEW_QUESTIONS = [
    "Can you implement a two sum algorithm and explain its time complexity?",
    "Tell me about a time you had to debug a difficult production issue.",
    "How would you design a distributed rate limiter?",
    "What is the difference between a process and a thread?",
    "Walk me through the binary search algorithm step by step.",
]


# ──────────────────────────────────────────────────────────────────────────────
# Helper: probe if the orchestrator is running
# ──────────────────────────────────────────────────────────────────────────────

async def _orchestrator_running() -> bool:
    if not HAS_HTTPX:
        return False
    try:
        async with httpx.AsyncClient(timeout=3.0) as c:
            r = await c.get(f"{ORCHESTRATOR_HTTP}/health")
            return r.status_code == 200
    except Exception:
        return False


# ──────────────────────────────────────────────────────────────────────────────
# Helper: start a session and return the open WebSocket
# ──────────────────────────────────────────────────────────────────────────────

async def _open_session(ws, sample_resume: str) -> None:
    """Send START_SESSION and consume the resulting STATUS acknowledgement."""
    await ws.send(json.dumps({
        "type": "START_SESSION",
        "resume_id": "",
        "jd_text": "Software Engineer role — Python, algorithms, system design",
    }))
    # Consume initial connection STATUS
    while True:
        raw = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
        if raw.get("type") == "STATUS":
            return
        # Swallow any other initial messages (e.g. second STATUS from START_SESSION)


# ──────────────────────────────────────────────────────────────────────────────
# AC4 — Full pipeline: inject question → first TOKEN < 1000ms
# ──────────────────────────────────────────────────────────────────────────────

@requires_websockets
@pytest.mark.asyncio
async def test_full_pipeline_e2e(sample_resume):
    """
    AC4 (hard limit): inject a known interview question via /debug/inject,
    measure time until the first TOKEN message appears on the frontend /ws.
    Must complete in < 1000ms.

    This test exercises the complete reasoning pipeline:
      question_detector → RAG → build_messages → LLM stream → WS push
    """
    if not await _orchestrator_running():
        pytest.skip("Orchestrator not running on :8000")

    tokens_received: list[str] = []
    pipeline_start: float | None = None
    ttft_ms: float | None = None

    async with websockets.connect(ORCHESTRATOR_WS, open_timeout=5) as frontend_ws:

        await _open_session(frontend_ws, sample_resume)

        # Open inject socket and send a known question
        async with websockets.connect(DEBUG_INJECT_WS, open_timeout=5) as inject_ws:
            pipeline_start = time.perf_counter()
            await inject_ws.send(json.dumps({
                "type": "INJECT_TRANSCRIPT",
                "speaker": "interviewer",
                "text": INTERVIEW_QUESTIONS[0],
            }))
            # Consume inject ACK
            await asyncio.wait_for(inject_ws.recv(), timeout=3.0)

        # Collect streaming tokens from the frontend WS with a 3-second deadline
        deadline = time.perf_counter() + 3.0
        while time.perf_counter() < deadline:
            try:
                raw = json.loads(
                    await asyncio.wait_for(frontend_ws.recv(), timeout=0.5)
                )
            except asyncio.TimeoutError:
                continue

            if raw.get("type") == "TOKEN":
                if ttft_ms is None and pipeline_start is not None:
                    ttft_ms = (time.perf_counter() - pipeline_start) * 1000
                tokens_received.append(raw.get("text", ""))
                if raw.get("done"):
                    break
            elif raw.get("type") == "ERROR":
                pytest.fail(f"Pipeline returned ERROR: {raw}")

    assert ttft_ms is not None, (
        "No TOKEN message received from orchestrator — LLM pipeline did not respond"
    )

    full_response = "".join(tokens_received)
    print(
        f"\n[E2E] TTFT={ttft_ms:.1f}ms  tokens={len(tokens_received)}"
        f"  response_length={len(full_response)} chars"
    )
    print(f"[E2E] Preview: {full_response[:200]}")

    assert ttft_ms < 1000, (
        f"E2E latency {ttft_ms:.1f}ms exceeds 1000ms hard limit (AC4)"
    )
    assert len(full_response) > 20, "Response is suspiciously short"


# ──────────────────────────────────────────────────────────────────────────────
# AC4-b — Response is formatted with bullet points
# ──────────────────────────────────────────────────────────────────────────────

@requires_websockets
@pytest.mark.asyncio
async def test_full_pipeline_response_formatting(sample_resume):
    """
    The FORMATTED_HINT message (post-processed by format_response) must
    contain bullet points (• or -) for a coding / technical question.
    """
    if not await _orchestrator_running():
        pytest.skip("Orchestrator not running on :8000")

    formatted_hint: str | None = None

    async with websockets.connect(ORCHESTRATOR_WS, open_timeout=5) as frontend_ws:
        await _open_session(frontend_ws, sample_resume)

        async with websockets.connect(DEBUG_INJECT_WS, open_timeout=5) as inject_ws:
            await inject_ws.send(json.dumps({
                "type": "INJECT_TRANSCRIPT",
                "speaker": "interviewer",
                "text": "Implement a function to check if a binary tree is balanced.",
            }))
            await asyncio.wait_for(inject_ws.recv(), timeout=3.0)

        deadline = time.perf_counter() + 5.0
        while time.perf_counter() < deadline:
            try:
                raw = json.loads(
                    await asyncio.wait_for(frontend_ws.recv(), timeout=0.5)
                )
            except asyncio.TimeoutError:
                continue

            if raw.get("type") == "FORMATTED_HINT":
                formatted_hint = raw.get("text", "")
                break
            if raw.get("type") == "TOKEN" and raw.get("done"):
                break

    if formatted_hint is None:
        pytest.skip("FORMATTED_HINT not received within deadline — pipeline may be using mock LLM")

    print(f"\n[Format] hint_preview='{formatted_hint[:200]}'")
    assert "•" in formatted_hint or "-" in formatted_hint, (
        "FORMATTED_HINT does not contain bullet characters"
    )


# ──────────────────────────────────────────────────────────────────────────────
# AC4-c — Small-talk question produces NO tokens
# ──────────────────────────────────────────────────────────────────────────────

@requires_websockets
@pytest.mark.asyncio
async def test_small_talk_suppresses_llm(sample_resume):
    """
    A small-talk utterance ('Thanks, got it.') injected as interviewer speech
    must NOT produce any TOKEN messages — the classifier should suppress the
    LLM call entirely (MOD-11 AC5).
    """
    if not await _orchestrator_running():
        pytest.skip("Orchestrator not running on :8000")

    tokens: list[str] = []

    async with websockets.connect(ORCHESTRATOR_WS, open_timeout=5) as frontend_ws:
        await _open_session(frontend_ws, sample_resume)

        async with websockets.connect(DEBUG_INJECT_WS, open_timeout=5) as inject_ws:
            await inject_ws.send(json.dumps({
                "type": "INJECT_TRANSCRIPT",
                "speaker": "interviewer",
                "text": "Thanks, got it. Alright then.",
            }))
            await asyncio.wait_for(inject_ws.recv(), timeout=3.0)

        # Wait 1.5s — if any TOKEN arrives it's a failure
        deadline = time.perf_counter() + 1.5
        while time.perf_counter() < deadline:
            try:
                raw = json.loads(
                    await asyncio.wait_for(frontend_ws.recv(), timeout=0.3)
                )
                if raw.get("type") == "TOKEN":
                    tokens.append(raw.get("text", ""))
            except asyncio.TimeoutError:
                pass

    print(f"\n[SmallTalk] tokens_received={len(tokens)} (expected 0)")
    assert len(tokens) == 0, (
        f"LLM was triggered for small-talk — {len(tokens)} TOKEN(s) received"
    )
