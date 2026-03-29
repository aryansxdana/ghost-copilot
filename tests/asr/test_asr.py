"""
MOD-05 acceptance criteria tests — Parakeet ASR Service.

Requires the ASR service to be running on ws://localhost:9000/v1/realtime
before executing.

Run:
    python tests/asr/test_asr.py

Or with pytest:
    pytest tests/asr/test_asr.py -v
"""

import asyncio
import json
import math
import struct
import sys
import time
from pathlib import Path

# ── Helpers ────────────────────────────────────────────────────────────────────

SAMPLE_RATE = 16_000


def _sine_wave_pcm16(freq_hz: float, duration_ms: int, amplitude: float = 0.6) -> bytes:
    n = int(SAMPLE_RATE * duration_ms / 1000)
    samples = [
        int(amplitude * 32767 * math.sin(2 * math.pi * freq_hz * i / SAMPLE_RATE))
        for i in range(n)
    ]
    return struct.pack(f"<{n}h", *samples)


def _silence_pcm16(duration_ms: int) -> bytes:
    return bytes(int(SAMPLE_RATE * duration_ms / 1000) * 2)


# ── Test helpers ───────────────────────────────────────────────────────────────

async def _connect():
    try:
        import websockets
        ws = await websockets.connect(
            "ws://localhost:9000/v1/realtime",
            open_timeout=5,
        )
        return ws
    except Exception as exc:
        print(f"  ERROR: Cannot connect to ASR service: {exc}")
        print("  Make sure the ASR service is running first:")
        print("    Path A: docker compose up -d   (from services/asr/)")
        print("    Path B: python3 services/asr/parakeet_cpp/server.py")
        return None


async def _send_audio_and_receive(audio: bytes) -> tuple[dict | None, float]:
    """Send audio through full IC-02 protocol, return (FINAL message, latency_ms)."""
    ws = await _connect()
    if ws is None:
        return None, 0.0

    try:
        # START_STREAM
        await ws.send(json.dumps({
            "type": "START_STREAM",
            "sample_rate": SAMPLE_RATE,
            "channels": 1,
        }))

        # Send audio in 800-byte chunks (matching MOD-03 output)
        CHUNK = 800
        for i in range(0, len(audio), CHUNK):
            await ws.send(audio[i:i + CHUNK])

        # END_STREAM + measure latency to FINAL
        t0 = time.perf_counter()
        await ws.send(json.dumps({"type": "END_STREAM"}))

        msg = await asyncio.wait_for(ws.recv(), timeout=10.0)
        latency_ms = (time.perf_counter() - t0) * 1000

        return json.loads(msg), latency_ms
    finally:
        await ws.close()


# ── AC1: Service accepts WebSocket connections ─────────────────────────────────

async def test_ac1_connection():
    """AC1: Service starts and accepts WebSocket connections on port 9000."""
    ws = await _connect()
    if ws is None:
        return False
    await ws.close()
    print("  AC1: PASS — connected to ws://localhost:9000/v1/realtime")
    return True


# ── AC2: FINAL message returned for audio ─────────────────────────────────────

async def test_ac2_returns_transcript():
    """AC2: Sending audio returns FINAL JSON with a 'text' field."""
    # 5 seconds of 440 Hz tone (proxy for speech)
    audio = _sine_wave_pcm16(440, 5000)
    msg, latency_ms = await _send_audio_and_receive(audio)

    if msg is None:
        return False

    assert msg.get("type") == "FINAL", f"Expected FINAL, got: {msg}"
    assert "text" in msg, f"No 'text' field in response: {msg}"
    print(f"  AC2: PASS — received FINAL with text='{msg['text'][:60]}…'")
    return True


# ── AC3: Latency < 500ms for 10s chunk ────────────────────────────────────────

async def test_ac3_latency():
    """AC3: END_STREAM → FINAL latency < 500ms for a 10-second audio chunk."""
    audio = _sine_wave_pcm16(440, 10_000)
    msg, latency_ms = await _send_audio_and_receive(audio)

    if msg is None:
        return False

    print(f"  AC3: latency = {latency_ms:.1f}ms (target < 500ms)")
    assert latency_ms < 500, f"Latency too high: {latency_ms:.1f}ms"
    print("  AC3: PASS")
    return True


# ── AC4: Service recovers after client disconnect ─────────────────────────────

async def test_ac4_reconnect_recovery():
    """AC4: After abrupt disconnect, next connection works normally."""
    # First connection — abrupt close mid-stream
    ws = await _connect()
    if ws is None:
        return False

    await ws.send(json.dumps({"type": "START_STREAM", "sample_rate": 16000, "channels": 1}))
    await ws.send(_silence_pcm16(500))
    await ws.close()  # disconnect without END_STREAM

    await asyncio.sleep(0.5)  # give server time to clean up

    # Second connection should work fine
    audio = _silence_pcm16(1000)
    msg, _ = await _send_audio_and_receive(audio)
    if msg is None:
        return False

    assert msg.get("type") == "FINAL", f"Expected FINAL after reconnect, got: {msg}"
    print("  AC4: PASS — service recovered after abrupt disconnect")
    return True


# ── Runner ─────────────────────────────────────────────────────────────────────

async def _run_all():
    tests = [
        ("AC1 — WebSocket connection",      test_ac1_connection),
        ("AC2 — Returns FINAL transcript",  test_ac2_returns_transcript),
        ("AC3 — Latency < 500ms (10s)",     test_ac3_latency),
        ("AC4 — Recovers after disconnect", test_ac4_reconnect_recovery),
    ]

    passed = failed = 0
    for name, coro in tests:
        print(f"\n[{name}]")
        try:
            ok = await coro()
            if ok:
                passed += 1
            else:
                failed += 1
                print(f"  FAIL: returned False (service not running?)")
        except AssertionError as e:
            print(f"  FAIL: {e}")
            failed += 1
        except Exception as e:
            print(f"  ERROR: {e}")
            failed += 1

    print(f"\n{'=' * 50}")
    print(f"Results: {passed} passed, {failed} failed")
    print("NOTE: AC5 (platform-specific test) is documented in services/asr/README.md")
    return failed == 0


if __name__ == "__main__":
    ok = asyncio.run(_run_all())
    sys.exit(0 if ok else 1)
