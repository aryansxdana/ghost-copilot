"""
GhostCopilot — Parakeet ASR WebSocket Server (Path B: parakeet.cpp / Apple Silicon)

Bridges IC-02 WebSocket protocol to the parakeet.cpp binary via subprocess.

Usage:
    python3 server.py [--binary /path/to/parakeet] [--model /path/to/model.gguf]

Defaults to paths created by setup.sh in the same directory.
"""

import argparse
import asyncio
import json
import logging
import subprocess
import tempfile
import time
import wave
import os
from pathlib import Path

import numpy as np
import websockets
from websockets.server import WebSocketServerProtocol

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [ASR-cpp] %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

SCRIPT_DIR = Path(__file__).parent
DEFAULT_BINARY = SCRIPT_DIR / "parakeet.cpp" / "build" / "parakeet"
DEFAULT_MODEL = SCRIPT_DIR / "parakeet.cpp" / "models" / "parakeet-tdt-0.6b-v3-Q8_0.gguf"


def _pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 16_000) -> bytes:
    """Wrap raw PCM16 bytes in a WAV container (in-memory)."""
    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _transcribe_with_cpp(binary: Path, model: Path, pcm_bytes: bytes, sample_rate: int) -> str:
    """Write audio to a temp WAV file, run parakeet.cpp binary, return transcript."""
    wav_data = _pcm16_to_wav(pcm_bytes, sample_rate)

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(wav_data)
        tmp_path = f.name

    try:
        result = subprocess.run(
            [str(binary), "-m", str(model), "-f", tmp_path, "--output-json"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            logger.error("parakeet.cpp stderr: %s", result.stderr)
            return ""

        # Parse JSON output from parakeet.cpp
        try:
            data = json.loads(result.stdout)
            return data.get("text", "").strip()
        except json.JSONDecodeError:
            # Fallback: treat entire stdout as transcript
            return result.stdout.strip()
    finally:
        os.unlink(tmp_path)


class _Session:
    def __init__(self, ws: WebSocketServerProtocol, binary: Path, model: Path):
        self.ws = ws
        self.binary = binary
        self.model = model
        self.audio_frames: list[bytes] = []
        self.started = False
        self.sample_rate = 16_000

    async def send_json(self, obj: dict) -> None:
        await self.ws.send(json.dumps(obj))

    async def transcribe_and_send(self) -> None:
        if not self.audio_frames:
            return

        t0 = time.perf_counter()
        raw = b"".join(self.audio_frames)

        text = await asyncio.get_event_loop().run_in_executor(
            None,
            _transcribe_with_cpp,
            self.binary, self.model, raw, self.sample_rate,
        )

        latency_ms = (time.perf_counter() - t0) * 1000
        logger.info("Transcribed %d bytes → %d chars in %.1fms", len(raw), len(text), latency_ms)

        await self.send_json({
            "type": "FINAL",
            "text": text,
            "words": [],  # parakeet.cpp may not expose word timestamps yet
            "speaker": "unknown",
        })
        self.audio_frames.clear()


async def _handle_client(
    ws: WebSocketServerProtocol, path: str, binary: Path, model: Path
) -> None:
    logger.info("Client connected: %s", ws.remote_address)
    session = _Session(ws, binary, model)
    try:
        async for message in ws:
            if isinstance(message, bytes):
                if session.started:
                    session.audio_frames.append(message)
            elif isinstance(message, str):
                try:
                    ctrl = json.loads(message)
                except json.JSONDecodeError:
                    continue
                t = ctrl.get("type", "")
                if t == "START_STREAM":
                    session.started = True
                    session.sample_rate = ctrl.get("sample_rate", 16_000)
                    session.audio_frames.clear()
                elif t == "END_STREAM":
                    session.started = False
                    await session.transcribe_and_send()
    except websockets.exceptions.ConnectionClosedOK:
        logger.info("Client disconnected: %s", ws.remote_address)
    except Exception as exc:
        logger.error("Session error: %s", exc)


async def _main(binary: Path, model: Path) -> None:
    if not binary.exists():
        logger.warning("parakeet.cpp binary not found at %s — run setup.sh first", binary)
    if not model.exists():
        logger.warning("Model not found at %s — run setup.sh first", model)

    logger.info("Parakeet ASR (Path B) starting on ws://0.0.0.0:9000/v1/realtime")

    handler = lambda ws, path: _handle_client(ws, path, binary, model)

    async with websockets.serve(handler, "0.0.0.0", 9000, max_size=10 * 1024 * 1024):
        logger.info("ASR service ready.")
        await asyncio.Future()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, default=DEFAULT_BINARY)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    args = parser.parse_args()
    asyncio.run(_main(args.binary, args.model))
