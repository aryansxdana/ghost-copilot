import numpy as np
import onnxruntime as ort
from pathlib import Path
import urllib.request
import logging

logger = logging.getLogger(__name__)

MODEL_URL = (
    "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx"
)
MODEL_PATH = Path(__file__).parent / "models" / "silero_vad.onnx"

# Silero VAD at 16kHz expects exactly 512 samples per inference call.
SILERO_CHUNK_SAMPLES = 512


class SileroVAD:
    """
    Thin wrapper around the Silero VAD ONNX model.

    Usage::

        vad = SileroVAD()
        prob = vad.process_chunk(pcm16_bytes_30ms)   # → 0.0 … 1.0
        vad.reset()   # clear LSTM state between utterances
    """

    def __init__(self, threshold: float = 0.5, sample_rate: int = 16_000):
        self.threshold = threshold
        self.sample_rate = sample_rate
        self._download_model_if_needed()
        self.session = ort.InferenceSession(
            str(MODEL_PATH),
            providers=["CPUExecutionProvider"],
        )
        self._reset_state()

    # ──────────────────────────────────────────────────────────────────────────
    # Public API (matches IC-07)
    # ──────────────────────────────────────────────────────────────────────────

    def process_chunk(self, audio_bytes: bytes, sample_rate: int = 16_000) -> float:
        """
        Process one 30 ms chunk of PCM16 audio.

        Args:
            audio_bytes: Raw PCM16 little-endian bytes (≈960 bytes for 30 ms at 16kHz).
            sample_rate: Must be 16000 (8000 also supported by Silero but we don't use it).

        Returns:
            Speech probability in [0.0, 1.0].
        """
        audio = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0

        # Silero requires exactly SILERO_CHUNK_SAMPLES — pad or trim
        if len(audio) < SILERO_CHUNK_SAMPLES:
            audio = np.pad(audio, (0, SILERO_CHUNK_SAMPLES - len(audio)))
        audio = audio[:SILERO_CHUNK_SAMPLES].reshape(1, -1)

        inputs = {
            "input": audio,
            "sr": np.array(sample_rate, dtype=np.int64),
            "h": self._h,
            "c": self._c,
        }
        out, self._h, self._c = self.session.run(None, inputs)
        return float(out[0][0])

    def reset(self) -> None:
        """Reset LSTM hidden state (call between utterances)."""
        self._reset_state()

    # ──────────────────────────────────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _reset_state(self) -> None:
        self._h = np.zeros((2, 1, 64), dtype=np.float32)
        self._c = np.zeros((2, 1, 64), dtype=np.float32)

    @staticmethod
    def _download_model_if_needed() -> None:
        MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        if MODEL_PATH.exists():
            return
        logger.info("Downloading Silero VAD ONNX model … (one-time, ~2 MB)")
        try:
            urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
            logger.info("Silero VAD model downloaded to %s", MODEL_PATH)
        except Exception as exc:
            raise RuntimeError(
                f"Failed to download Silero VAD model from {MODEL_URL}: {exc}"
            ) from exc
