"""
services/orchestrator/asr_client.py
MOD-08: WebSocket client for Parakeet ASR service (IC-02).

Connects to ws://localhost:9000/v1/realtime, streams PCM16 audio,
waits for a FINAL transcript, then closes the connection.

Each call opens a fresh WebSocket — keeps things simple and avoids
per-session connection lifecycle complexity.
"""

from __future__ import annotations

import json
import logging

import websockets
from websockets.exceptions import WebSocketException

from config import ASR_URL

logger = logging.getLogger(__name__)

# IC-02: send audio in 800-byte frames (25 ms at 16kHz PCM16)
_FRAME_SIZE = 800


async def transcribe_utterance(audio_bytes: bytes) -> str:
    """
    Send a complete utterance to Parakeet ASR and return the transcript.

    Protocol (IC-02):
      1. Send START_STREAM control frame (JSON)
      2. Send audio in _FRAME_SIZE byte chunks (binary)
      3. Send END_STREAM control frame (JSON)
      4. Consume messages until FINAL received

    Returns:
        Transcript string, or "" on error / empty result.
    """
    if not audio_bytes:
        return ""

    try:
        async with websockets.connect(ASR_URL) as ws:
            # Step 1 — start stream
            await ws.send(json.dumps({
                "type": "START_STREAM",
                "sample_rate": 16000,
                "channels": 1,
            }))

            # Step 2 — stream audio frames
            for offset in range(0, len(audio_bytes), _FRAME_SIZE):
                await ws.send(audio_bytes[offset: offset + _FRAME_SIZE])

            # Step 3 — signal end
            await ws.send(json.dumps({"type": "END_STREAM"}))

            # Step 4 — wait for FINAL (skip PARTIAL messages)
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    continue

                msg_type = msg.get("type")
                if msg_type == "FINAL":
                    text = msg.get("text", "").strip()
                    logger.debug("ASR FINAL: %r", text)
                    return text
                # PARTIAL messages are ignored — we only care about final result

    except WebSocketException as exc:
        logger.error("ASR WebSocket error: %s", exc)
    except Exception as exc:
        logger.error("ASR unexpected error: %s", exc)

    return ""
