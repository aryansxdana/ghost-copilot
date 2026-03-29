"""
GhostCopilot — Parakeet ASR WebSocket Server (Path A: NVIDIA/NeMo)

Listens on ws://localhost:9000/v1/realtime
Implements IC-02 (see INTERFACES.md).

Protocol:
  Upstream  → binary PCM16 frames + JSON control (START_STREAM / END_STREAM)
  Downstream→ JSON {type: PARTIAL|FINAL, text, words, speaker}
"""

import asyncio
import json
import logging
import time
from typing import Optional

import numpy as np
import websockets
from websockets.server import WebSocketServerProtocol

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [ASR] %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

# ── Model loading ──────────────────────────────────────────────────────────────

try:
    import nemo.collections.asr as nemo_asr
    logger.info("Loading Parakeet TDT 0.6B v3 model …")
    _model = nemo_asr.models.ASRModel.from_pretrained("nvidia/parakeet-tdt-0.6b-v3")
    _model.eval()
    logger.info("Model ready.")
except Exception as exc:
    logger.error("Failed to load NeMo model: %s", exc)
    _model = None


# ── WebSocket handler ──────────────────────────────────────────────────────────

class _Session:
    """Holds per-connection state."""

    def __init__(self, ws: WebSocketServerProtocol):
        self.ws = ws
        self.audio_frames: list[bytes] = []
        self.started: bool = False
        self.sample_rate: int = 16_000

    async def send_json(self, obj: dict) -> None:
        await self.ws.send(json.dumps(obj))

    async def transcribe_and_send(self) -> None:
        """Transcribe accumulated audio and send FINAL response."""
        if not self.audio_frames:
            return

        t0 = time.perf_counter()
        raw = b"".join(self.audio_frames)
        pcm_i16 = np.frombuffer(raw, dtype=np.int16)
        pcm_f32 = pcm_i16.astype(np.float32) / 32768.0

        if _model is None:
            # Graceful fallback when model unavailable
            await self.send_json({
                "type": "FINAL",
                "text": "[ASR model unavailable]",
                "words": [],
                "speaker": "unknown",
            })
            return

        try:
            # NeMo expects a list of 1-D float32 arrays
            results = _model.transcribe([pcm_f32], batch_size=1)
            text = results[0] if results else ""

            # Attempt word-level timestamps (available on TDT models)
            words = []
            if hasattr(results, "timestep") and results.timestep:
                for w in results.timestep[0]:
                    words.append({
                        "word": w.word,
                        "start_ms": int(w.start * 1000),
                        "end_ms": int(w.end * 1000),
                    })

            latency_ms = (time.perf_counter() - t0) * 1000
            logger.info("Transcribed %d bytes → %d chars in %.1fms", len(raw), len(text), latency_ms)

            await self.send_json({
                "type": "FINAL",
                "text": text,
                "words": words,
                "speaker": "unknown",
            })
        except Exception as exc:
            logger.error("Transcription error: %s", exc)
            await self.send_json({
                "type": "ERROR",
                "code": "ASR_TIMEOUT",
                "message": str(exc),
            })

        self.audio_frames.clear()


async def _handle_client(ws: WebSocketServerProtocol, path: str) -> None:
    """Handle one WebSocket connection (IC-02)."""
    logger.info("Client connected: %s", ws.remote_address)
    session = _Session(ws)

    try:
        async for message in ws:
            if isinstance(message, bytes):
                # Binary audio frame
                if session.started:
                    session.audio_frames.append(message)

            elif isinstance(message, str):
                try:
                    ctrl = json.loads(message)
                except json.JSONDecodeError:
                    continue

                msg_type = ctrl.get("type", "")

                if msg_type == "START_STREAM":
                    session.started = True
                    session.sample_rate = ctrl.get("sample_rate", 16_000)
                    session.audio_frames.clear()
                    logger.info("Stream started (rate=%d)", session.sample_rate)

                elif msg_type == "END_STREAM":
                    session.started = False
                    await session.transcribe_and_send()

    except websockets.exceptions.ConnectionClosedOK:
        logger.info("Client disconnected cleanly: %s", ws.remote_address)
    except websockets.exceptions.ConnectionClosedError as exc:
        logger.warning("Client disconnected with error: %s", exc)
    except Exception as exc:
        logger.error("Unhandled error: %s", exc)


# ── Main ───────────────────────────────────────────────────────────────────────

async def _main() -> None:
    logger.info("Parakeet ASR service starting on ws://0.0.0.0:9000/v1/realtime")
    async with websockets.serve(
        _handle_client,
        "0.0.0.0",
        9000,
        ping_interval=20,
        ping_timeout=30,
        max_size=10 * 1024 * 1024,  # 10 MB max message
    ):
        logger.info("ASR service ready.")
        await asyncio.Future()  # run forever


if __name__ == "__main__":
    asyncio.run(_main())
