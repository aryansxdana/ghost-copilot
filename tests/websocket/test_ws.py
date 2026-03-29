"""
tests/websocket/test_ws.py
MOD-09: WebSocket integration tests for the orchestrator transport layer.

Run against a live orchestrator:
    cd services/orchestrator && uvicorn main:app --port 8000 &
    pytest tests/websocket/test_ws.py -v

Requirements:
    pip install pytest pytest-asyncio websockets httpx
"""

from __future__ import annotations

import asyncio
import json
import time

import httpx
import pytest
import websockets
from websockets.legacy.client import WebSocketClientProtocol

BASE_HTTP = "http://localhost:8000"
BASE_WS   = "ws://localhost:8000"

# ── Helpers ───────────────────────────────────────────────────────────────────

async def open_ws(path: str = "/ws") -> WebSocketClientProtocol:
    """Open a WebSocket connection and return the client."""
    return await websockets.connect(f"{BASE_WS}{path}")


async def recv_json(ws: WebSocketClientProtocol, timeout: float = 3.0) -> dict:
    """Receive and parse one JSON message with a timeout."""
    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
    return json.loads(raw)  # type: ignore[arg-type]


# ── Test 1: Connect → STATUS ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_connect_and_receive_status():
    """
    AC1: WebSocket connection from React UI to orchestrator establishes
    within 500ms of app launch, and the server immediately sends STATUS.
    """
    t0 = time.monotonic()
    async with await open_ws() as ws:
        elapsed_ms = (time.monotonic() - t0) * 1000
        assert elapsed_ms < 500, f"Connection took {elapsed_ms:.0f}ms (> 500ms)"

        msg = await recv_json(ws)
        assert msg["type"] == "STATUS", f"Expected STATUS, got {msg['type']}"
        assert "Connected" in msg["message"] or "session" in msg["message"].lower()


# ── Test 2: START_SESSION → STATUS ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_start_session():
    """
    AC5 (partial): After reconnect the UI resumes showing tokens.
    Here we verify the orchestrator acknowledges START_SESSION.
    """
    async with await open_ws() as ws:
        await recv_json(ws)  # Consume the initial STATUS

        await ws.send(json.dumps({
            "type": "START_SESSION",
            "resume_id": "test-resume-01",
            "jd_text": "Senior Python engineer at Acme Corp",
            "seq": 0,
        }))

        response = await recv_json(ws)
        assert response["type"] == "STATUS"
        assert "started" in response["message"].lower() or "session" in response["message"].lower()


# ── Test 3: PING → PONG latency ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_ping_pong_latency():
    """
    AC2: PING→PONG round trip is < 5ms on localhost.
    Measured over 10 samples; median must be < 5ms.
    """
    async with await open_ws() as ws:
        await recv_json(ws)  # Consume STATUS

        latencies: list[float] = []
        for i in range(10):
            ts = int(time.time() * 1000)
            await ws.send(json.dumps({"type": "PING", "ts": ts, "seq": i + 1}))
            pong = await recv_json(ws)
            assert pong["type"] == "PONG", f"Expected PONG, got {pong}"
            assert pong["ts"] == ts, "PONG timestamp mismatch"
            rtt = time.time() * 1000 - ts
            latencies.append(rtt)

        median_ms = sorted(latencies)[len(latencies) // 2]
        print(f"\n  PING/PONG median RTT: {median_ms:.2f}ms  (samples: {latencies})")
        assert median_ms < 5, f"Median latency {median_ms:.2f}ms exceeds 5ms target"


# ── Test 4: Reconnect resumes session ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_reconnect_resumes():
    """
    AC3: If orchestrator is restarted, the frontend auto-reconnects within 5s.
    Simulated here by closing the WS and opening a new one within 5s.
    """
    # First connection
    async with await open_ws() as ws:
        await recv_json(ws)  # STATUS
        await ws.send(json.dumps({
            "type": "START_SESSION",
            "resume_id": "reconnect-test",
            "jd_text": "Software engineer",
            "seq": 0,
        }))
        await recv_json(ws)  # START_SESSION STATUS

    # Simulate reconnect within 5s
    t0 = time.monotonic()
    async with await open_ws() as ws2:
        elapsed = time.monotonic() - t0
        assert elapsed < 5.0, f"Reconnect took {elapsed:.2f}s (> 5s)"

        msg = await recv_json(ws2)
        assert msg["type"] == "STATUS"

        # Re-send START_SESSION (mirrors useWebSocket auto-restore logic)
        await ws2.send(json.dumps({
            "type": "START_SESSION",
            "resume_id": "reconnect-test",
            "jd_text": "Software engineer",
            "seq": 1,
        }))
        msg2 = await recv_json(ws2)
        assert msg2["type"] == "STATUS"


# ── Test 5: Backpressure — 500 rapid audio frames ────────────────────────────

@pytest.mark.asyncio
async def test_audio_backpressure():
    """
    AC4: Sending 500 audio frames in rapid succession doesn't crash
    the orchestrator. We verify the /health endpoint still responds.
    """
    # 800 bytes = one 50ms PCM16 frame at 16kHz mono
    FRAME = b'\x00\x01' * 400  # 800 bytes of near-silence

    async with await open_ws("/audio-ingest") as ws:
        # Send metadata frame first
        await ws.send(json.dumps({
            "type": "AUDIO_META",
            "source": "mic",
            "sample_rate": 16000,
            "channels": 1,
        }))

        # Blast 500 binary frames
        for _ in range(500):
            await ws.send(FRAME)

        # Small pause to let the server process
        await asyncio.sleep(0.1)

    # Verify orchestrator is still alive
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{BASE_HTTP}/health", timeout=2.0)
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# ── Test 6: Health endpoint ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_endpoint():
    """Basic smoke test: /health returns 200 with expected fields."""
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{BASE_HTTP}/health", timeout=2.0)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "service" in body
    assert "ws_sessions" in body
