from collections import deque
from typing import Tuple
import logging

from .silero_vad import SileroVAD

logger = logging.getLogger(__name__)

# IC-06: MOD-03 sends 50ms chunks = 800 bytes at 16kHz PCM16
BYTES_PER_SAMPLE = 2  # PCM16
SAMPLE_RATE = 16_000

# Silero runs on 30ms sub-chunks internally
VAD_CHUNK_MS = 30
VAD_CHUNK_SAMPLES = int(SAMPLE_RATE * VAD_CHUNK_MS / 1000)   # 480 samples
VAD_CHUNK_BYTES = VAD_CHUNK_SAMPLES * BYTES_PER_SAMPLE         # 960 bytes

# MOD-03 output: 50ms chunks
INPUT_CHUNK_MS = 50
INPUT_CHUNK_BYTES = int(SAMPLE_RATE * INPUT_CHUNK_MS / 1000) * BYTES_PER_SAMPLE  # 1600 bytes
# Wait — MOD-03 spec says 800 bytes (50ms × 16000 × 2 = 1600, but spec says 800).
# Spec: "800 bytes per chunk at 16kHz". 800 / 2 = 400 samples = 25ms.
# We'll accept whatever comes in and rechunk to 30ms sub-chunks.


class UtteranceBuffer:
    """
    Accumulates incoming PCM16 audio, runs Silero VAD on 30 ms sub-chunks,
    and signals end-of-utterance after sustained silence.

    Implements IC-07::

        def process_chunk(audio_bytes, sample_rate=16000) -> float
        def is_end_of_utterance(history, silence_ms=500) -> bool

    Typical usage inside the orchestrator::

        buf = UtteranceBuffer()
        for raw_chunk in audio_stream:          # 50ms chunks from MOD-03
            prob, is_eou = buf.ingest_50ms(raw_chunk)
            if is_eou:
                audio = buf.flush()
                send_to_asr(audio)
    """

    def __init__(
        self,
        silence_threshold_ms: int = 500,
        speech_threshold: float = 0.5,
        sample_rate: int = SAMPLE_RATE,
    ):
        self.silence_threshold_ms = silence_threshold_ms
        self.speech_threshold = speech_threshold
        self.sample_rate = sample_rate

        self.vad = SileroVAD(threshold=speech_threshold, sample_rate=sample_rate)

        # Number of 30ms chunks that constitute "sustained silence"
        self._silence_chunks = silence_threshold_ms // VAD_CHUNK_MS  # e.g. 500//30 ≈ 16

        # Rolling probability history (maxlen = ~3s worth of 30ms chunks)
        self._prob_history: deque[float] = deque(maxlen=200)

        # Accumulate speech bytes for flushing to ASR
        self._audio_buffer: list[bytes] = []

        # Leftover bytes when incoming chunks don't align to VAD_CHUNK_BYTES
        self._carry: bytes = b""

        # Track whether we've seen any speech so we don't false-trigger on silence at startup
        self._seen_speech: bool = False

    # ── Public interface (IC-07) ───────────────────────────────────────────────

    def process_chunk(self, audio_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> float:
        """
        IC-07 compliant: feed one 30ms chunk, return speech probability.
        Does NOT accumulate audio — use ingest_50ms for the full pipeline.
        """
        return self.vad.process_chunk(audio_bytes, sample_rate)

    @staticmethod
    def is_end_of_utterance(history: list[float], silence_ms: int = 500) -> bool:
        """
        IC-07 compliant: given a flat probability list, decide if silence threshold met.
        Stateless helper — can be called externally with any history.
        """
        chunks_needed = silence_ms // VAD_CHUNK_MS
        if len(history) < chunks_needed:
            return False
        recent = history[-chunks_needed:]
        return all(p < 0.5 for p in recent)

    # ── Main pipeline entry ───────────────────────────────────────────────────

    def ingest_50ms(self, pcm16_bytes: bytes) -> Tuple[float, bool]:
        """
        Feed one 50ms (or 25ms — whatever MOD-03 sends) PCM16 chunk.

        Returns:
            (latest_speech_prob, is_end_of_utterance)
        """
        self._carry += pcm16_bytes
        last_prob = 0.0

        # Process as many full 30ms sub-chunks as available
        while len(self._carry) >= VAD_CHUNK_BYTES:
            sub_chunk = self._carry[:VAD_CHUNK_BYTES]
            self._carry = self._carry[VAD_CHUNK_BYTES:]

            prob = self.vad.process_chunk(sub_chunk, self.sample_rate)
            self._prob_history.append(prob)
            last_prob = prob

            if prob >= self.speech_threshold:
                self._seen_speech = True
                self._audio_buffer.append(sub_chunk)

        eou = self._check_eou()
        return last_prob, eou

    def flush(self) -> bytes:
        """
        Return accumulated speech audio and reset state.
        Call this after is_end_of_utterance → True.
        """
        if not self._audio_buffer:
            return b""
        result = b"".join(self._audio_buffer)
        self._reset()
        logger.debug("UtteranceBuffer flushed %d bytes", len(result))
        return result

    def reset(self) -> None:
        """Hard reset — clears everything including VAD LSTM state."""
        self._reset()

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _check_eou(self) -> bool:
        if not self._seen_speech:
            return False
        if len(self._prob_history) < self._silence_chunks:
            return False
        recent = list(self._prob_history)[-self._silence_chunks:]
        return all(p < self.speech_threshold for p in recent)

    def _reset(self) -> None:
        self._audio_buffer.clear()
        self._prob_history.clear()
        self._carry = b""
        self._seen_speech = False
        self.vad.reset()
