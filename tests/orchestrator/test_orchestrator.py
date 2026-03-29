"""
tests/orchestrator/test_orchestrator.py
MOD-08: Acceptance criteria tests for the Central Orchestrator.

AC1: Orchestrator starts without errors.
AC2: Frontend WebSocket connects and receives STATUS on START_SESSION.
AC3: Mock audio chunk to /audio-ingest doesn't crash the server.
AC4: Mock FINAL transcript triggers a non-empty LLM streaming response.
AC5: Full pipeline completes within 500 ms on test hardware.

Run with:
    cd services/orchestrator
    pytest ../../tests/orchestrator/test_orchestrator.py -v
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from typing import AsyncGenerator

import pytest
import pytest_asyncio

# ── Path setup ────────────────────────────────────────────────────────────────
# Allow imports from the orchestrator package (flat layout).
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../services/orchestrator"))

# ── Unit tests (no network required) ──────────────────────────────────────────

class TestQuestionDetector:
    """Unit tests for question_detector.py — no I/O needed."""

    def test_question_mark(self):
        from question_detector import is_question_or_prompt
        assert is_question_or_prompt("Can you explain recursion?") is True

    def test_coding_prompt(self):
        from question_detector import is_question_or_prompt
        assert is_question_or_prompt("implement a binary search function") is True

    def test_short_utterance_skipped(self):
        from question_detector import is_question_or_prompt
        assert is_question_or_prompt("yes") is False

    def test_candidate_sentence_not_detected(self):
        from question_detector import is_question_or_prompt
        # Statement without question indicators
        assert is_question_or_prompt(
            "I have worked with Python for three years on backend services"
        ) is False

    def test_difference_between(self):
        from question_detector import is_question_or_prompt
        assert is_question_or_prompt(
            "What is the difference between a list and a tuple in Python"
        ) is True

    def test_empty_string(self):
        from question_detector import is_question_or_prompt
        assert is_question_or_prompt("") is False


class TestSessionManager:
    """Unit tests for session.py."""

    def test_create_and_get(self):
        from session import SessionManager
        mgr = SessionManager()
        s = mgr.create("sess-001")
        assert mgr.get("sess-001") is s

    def test_delete(self):
        from session import SessionManager
        mgr = SessionManager()
        mgr.create("sess-002")
        mgr.delete("sess-002")
        assert mgr.get("sess-002") is None

    def test_enqueue_backpressure(self):
        """Overflow the per-session audio queue — should not raise."""
        from session import Session
        s = Session(session_id="test-bp")
        # Fill to capacity + 10
        chunk = b"\x00" * 800
        for _ in range(210):
            s.enqueue_audio("mic", chunk)
        assert s._audio_queue.qsize() == 200  # maxsize is 200

    def test_transcript_as_text(self):
        from session import Session, TranscriptEntry
        s = Session(session_id="t1")
        s.transcript.append(TranscriptEntry("interviewer", "What is recursion?", 0))
        s.transcript.append(TranscriptEntry("candidate", "It is a function calling itself.", 1))
        text = s.transcript_as_text()
        assert "Interviewer" in text
        assert "You" in text


class TestConfig:
    """Smoke-test that config.py loads without errors."""

    def test_import(self):
        import config  # noqa: F401 — just verifying it doesn't blow up

    def test_defaults(self):
        import config
        assert config.ORCHESTRATOR_PORT > 0
        assert config.LLM_PORT > 0
        assert config.ASR_PORT > 0
        assert 0.0 < config.VAD_THRESHOLD < 1.0
        assert config.VAD_SILENCE_MS > 0
        assert config.RAG_TOP_K > 0


# ── Integration tests (require running orchestrator) ──────────────────────────

@pytest.fixture
def orchestrator_url() -> str:
    return "ws://localhost:8000"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ac1_health_endpoint():
    """AC1: Orchestrator /health returns 200 and ok status."""
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get("http://localhost:8000/health", timeout=3.0)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ac2_ws_connect_and_start_session(orchestrator_url):
    """AC2: Frontend WebSocket connects and receives STATUS on START_SESSION."""
    import websockets

    received = []
    async with websockets.connect(f"{orchestrator_url}/ws") as ws:
        # First message should be the connected STATUS
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=3.0))
        assert msg["type"] == "STATUS"
        received.append(msg)

        # Send START_SESSION
        await ws.send(json.dumps({
            "type": "START_SESSION",
            "resume_id": "Test candidate with Python experience",
            "jd_text": "We are looking for a Python backend engineer",
        }))

        # Expect a STATUS reply (session started)
        msg2 = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
        assert msg2["type"] in ("STATUS", "ERROR")
        received.append(msg2)

    assert len(received) >= 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ac3_audio_ingest_silence(orchestrator_url):
    """AC3: Sending mock silence to /audio-ingest doesn't crash the server."""
    import websockets

    silence = b"\x00" * 800  # 800 bytes of silence

    async with websockets.connect(f"{orchestrator_url}/audio-ingest") as ws:
        # Send metadata
        await ws.send(json.dumps({
            "type": "AUDIO_META",
            "source": "loopback",
            "sample_rate": 16000,
            "channels": 1,
        }))
        # Send 20 silence chunks (1 second)
        for _ in range(20):
            await ws.send(silence)
        await asyncio.sleep(0.1)

    # Verify server still responsive
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get("http://localhost:8000/health", timeout=3.0)
    assert r.status_code == 200


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ac4_debug_inject_triggers_llm(orchestrator_url):
    """
    AC4: Injecting a mock question via /debug/inject triggers a non-empty
    LLM streaming response on /ws.

    Requires GHOST_ENV=development (default).
    """
    import websockets

    tokens_received = []
    done_received = False

    async with websockets.connect(f"{orchestrator_url}/ws") as frontend_ws:
        # Connect and start session
        await asyncio.wait_for(frontend_ws.recv(), timeout=3.0)  # STATUS Connected

        await frontend_ws.send(json.dumps({
            "type": "START_SESSION",
            "resume_id": "Python engineer with 5 years experience in FastAPI and distributed systems",
            "jd_text": "Looking for a senior Python engineer to build scalable backend services",
        }))
        await asyncio.wait_for(frontend_ws.recv(), timeout=5.0)  # STATUS started

        # Inject a mock question
        async with websockets.connect(f"{orchestrator_url}/debug/inject") as inj_ws:
            await inj_ws.send(json.dumps({
                "speaker": "interviewer",
                "text": "Can you explain how you would design a rate limiter?",
            }))
            inject_ack = json.loads(await asyncio.wait_for(inj_ws.recv(), timeout=3.0))
            assert inject_ack.get("status") == "injected"

        # Collect tokens until done=True or timeout
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(frontend_ws.recv(), timeout=2.0)
                msg = json.loads(raw)
                if msg.get("type") == "TOKEN":
                    if msg.get("done"):
                        done_received = True
                        break
                    if msg.get("text"):
                        tokens_received.append(msg["text"])
            except asyncio.TimeoutError:
                break

    assert len(tokens_received) > 0, "Expected at least one LLM token"
    assert done_received, "Expected a done=True sentinel token"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ac5_end_to_end_latency(orchestrator_url):
    """
    AC5: Full pipeline (inject question → first LLM token) completes < 500ms.

    This measures from question injection to FIRST TOKEN received.
    Requires vLLM and Parakeet to be running.
    """
    import websockets

    async with websockets.connect(f"{orchestrator_url}/ws") as frontend_ws:
        await asyncio.wait_for(frontend_ws.recv(), timeout=3.0)
        await frontend_ws.send(json.dumps({
            "type": "START_SESSION",
            "resume_id": "Software engineer specializing in algorithms",
            "jd_text": "Algorithm engineer role at tech company",
        }))
        await asyncio.wait_for(frontend_ws.recv(), timeout=5.0)

        start_ts = time.monotonic()

        async with websockets.connect(f"{orchestrator_url}/debug/inject") as inj_ws:
            await inj_ws.send(json.dumps({
                "speaker": "interviewer",
                "text": "What is the time complexity of quicksort?",
            }))
            await asyncio.wait_for(inj_ws.recv(), timeout=3.0)

        # Wait for first TOKEN
        first_token_latency = None
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(frontend_ws.recv(), timeout=1.0)
                msg = json.loads(raw)
                if msg.get("type") == "TOKEN" and msg.get("text"):
                    first_token_latency = time.monotonic() - start_ts
                    break
            except asyncio.TimeoutError:
                break

    assert first_token_latency is not None, "No TOKEN received within deadline"
    print(f"\nFirst-token latency: {first_token_latency * 1000:.0f}ms")
    assert first_token_latency < 0.5, (
        f"Pipeline latency {first_token_latency * 1000:.0f}ms exceeds 500ms target"
    )
