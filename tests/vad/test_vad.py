"""
MOD-04 acceptance criteria tests.

Run from project root:
    cd services/orchestrator
    pip install -r requirements.txt
    python -m pytest ../../tests/vad/test_vad.py -v

Or standalone:
    python tests/vad/test_vad.py
"""

import sys
import time
import math
import struct
from pathlib import Path

# Allow running from project root without install
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT / "services" / "orchestrator"))

from vad import SileroVAD, UtteranceBuffer

SAMPLE_RATE = 16_000
VAD_CHUNK_MS = 30
VAD_CHUNK_SAMPLES = int(SAMPLE_RATE * VAD_CHUNK_MS / 1000)   # 480
VAD_CHUNK_BYTES = VAD_CHUNK_SAMPLES * 2                        # 960

INPUT_CHUNK_MS = 50
INPUT_CHUNK_BYTES = int(SAMPLE_RATE * INPUT_CHUNK_MS / 1000) * 2  # 1600


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _sine_wave_pcm16(freq_hz: float, duration_ms: int, amplitude: float = 0.8) -> bytes:
    """Generate a sine wave as raw PCM16 bytes."""
    n_samples = int(SAMPLE_RATE * duration_ms / 1000)
    samples = [
        int(amplitude * 32767 * math.sin(2 * math.pi * freq_hz * i / SAMPLE_RATE))
        for i in range(n_samples)
    ]
    return struct.pack(f"<{n_samples}h", *samples)


def _silence_pcm16(duration_ms: int) -> bytes:
    """Generate silence (zeros) as raw PCM16 bytes."""
    n_samples = int(SAMPLE_RATE * duration_ms / 1000)
    return bytes(n_samples * 2)


def _chunk_bytes(data: bytes, chunk_bytes: int):
    """Yield chunks of exactly chunk_bytes (zero-padded final chunk)."""
    for i in range(0, len(data), chunk_bytes):
        chunk = data[i : i + chunk_bytes]
        if len(chunk) < chunk_bytes:
            chunk = chunk + bytes(chunk_bytes - len(chunk))
        yield chunk


# ─── AC1: process_chunk latency < 1 ms ────────────────────────────────────────

def test_ac1_process_chunk_latency():
    """AC1: SileroVAD.process_chunk() must complete in < 1 ms per 30ms chunk."""
    vad = SileroVAD()
    chunk = _sine_wave_pcm16(440, VAD_CHUNK_MS)

    # Warm-up (ONNX JIT can be slow on first call)
    vad.process_chunk(chunk)

    times = []
    for _ in range(50):
        t0 = time.perf_counter()
        vad.process_chunk(chunk)
        times.append((time.perf_counter() - t0) * 1000)

    median_ms = sorted(times)[len(times) // 2]
    print(f"  AC1: median latency = {median_ms:.3f} ms (target < 1 ms)")
    assert median_ms < 1.0, f"VAD too slow: {median_ms:.3f} ms"
    print("  AC1: PASS")


# ─── AC2: sine wave → probability > 0.7 ───────────────────────────────────────

def test_ac2_speech_detection():
    """AC2: Feeding a 440 Hz sine wave (speech proxy) should yield prob > 0.7."""
    vad = SileroVAD()
    chunk = _sine_wave_pcm16(440, VAD_CHUNK_MS)
    probs = [vad.process_chunk(chunk) for _ in range(20)]
    max_prob = max(probs)
    print(f"  AC2: max speech prob on sine = {max_prob:.4f} (target > 0.7)")
    assert max_prob > 0.7, f"Expected prob > 0.7, got {max_prob:.4f}"
    print("  AC2: PASS")


# ─── AC3: silence → probability < 0.1 ─────────────────────────────────────────

def test_ac3_silence_detection():
    """AC3: Feeding silence (zeros) should yield prob < 0.1."""
    vad = SileroVAD()
    chunk = _silence_pcm16(VAD_CHUNK_MS)
    probs = [vad.process_chunk(chunk) for _ in range(20)]
    max_prob = max(probs)
    print(f"  AC3: max speech prob on silence = {max_prob:.4f} (target < 0.1)")
    assert max_prob < 0.1, f"Expected prob < 0.1, got {max_prob:.4f}"
    print("  AC3: PASS")


# ─── AC4: EOT triggers exactly once after 500ms silence ───────────────────────

def test_ac4_end_of_utterance():
    """AC4: EOT must trigger exactly once after 500 ms silence following speech."""
    buf = UtteranceBuffer(silence_threshold_ms=500, speech_threshold=0.5)

    # 1s of speech
    speech = _sine_wave_pcm16(440, 1000)
    # 700ms of silence (> 500ms threshold)
    silence = _silence_pcm16(700)
    audio = speech + silence

    eou_count = 0
    probs_trace = []

    for chunk in _chunk_bytes(audio, INPUT_CHUNK_BYTES):
        prob, is_eou = buf.ingest_50ms(chunk)
        probs_trace.append(round(prob, 3))
        if is_eou:
            eou_count += 1
            buf.flush()  # reset after EOT

    print(f"  AC4: EOT triggered {eou_count} time(s) (target: 1)")
    print(f"  AC4: prob trace (last 20): {probs_trace[-20:]}")
    assert eou_count == 1, f"Expected 1 EOT, got {eou_count}"
    print("  AC4: PASS")


# ─── AC5: flush() returns audio bytes and resets cleanly ──────────────────────

def test_ac5_flush_and_reset():
    """AC5: flush() returns accumulated speech bytes and resets buffer."""
    buf = UtteranceBuffer()

    # Feed speech
    speech = _sine_wave_pcm16(440, 500)
    for chunk in _chunk_bytes(speech, INPUT_CHUNK_BYTES):
        buf.ingest_50ms(chunk)

    flushed = buf.flush()
    print(f"  AC5: flush returned {len(flushed)} bytes")
    assert len(flushed) > 0, "flush() returned empty bytes after feeding speech"

    # After flush, buffer should be empty
    flushed2 = buf.flush()
    assert flushed2 == b"", f"Second flush should be empty, got {len(flushed2)} bytes"
    print("  AC5: PASS")


# ─── AC6: model auto-downloads and caches ─────────────────────────────────────

def test_ac6_model_auto_download():
    """AC6: SileroVAD initialises (downloads model if needed) without error."""
    from vad.silero_vad import MODEL_PATH
    vad = SileroVAD()  # This triggers download if model absent
    assert MODEL_PATH.exists(), f"Model not found at {MODEL_PATH}"
    print(f"  AC6: model cached at {MODEL_PATH}")
    print("  AC6: PASS")


# ─── Runner ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    tests = [
        test_ac6_model_auto_download,   # download first so other tests don't pay cold-start
        test_ac1_process_chunk_latency,
        test_ac2_speech_detection,
        test_ac3_silence_detection,
        test_ac4_end_of_utterance,
        test_ac5_flush_and_reset,
    ]

    passed = 0
    failed = 0
    for t in tests:
        print(f"\n[{t.__name__}]")
        try:
            t()
            passed += 1
        except AssertionError as e:
            print(f"  FAIL: {e}")
            failed += 1
        except Exception as e:
            print(f"  ERROR: {e}")
            failed += 1

    print(f"\n{'='*50}")
    print(f"Results: {passed} passed, {failed} failed")
    sys.exit(0 if failed == 0 else 1)
