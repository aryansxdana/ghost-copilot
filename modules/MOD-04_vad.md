# MOD-04: Voice Activity Detection (Silero VAD)

## Module Identity
- **ID:** MOD-04
- **Status:** NOT_STARTED
- **Dependencies:** MOD-03 (audio format defined — 16kHz PCM16 50ms chunks), MOD-00 (Python env)
- **Dependents:** MOD-08 (orchestrator imports this module)

## Mission
Implement the VAD module that runs inside the orchestrator process. It takes incoming 50ms audio chunks, determines if speech is happening, and emits an "end of utterance" signal when sustained silence is detected — triggering the flush of the audio buffer to the ASR engine.

---

## Context (Self-Contained)

### Why Silero VAD?
- Processes a 30ms chunk in **< 1ms on CPU** (no GPU needed)
- Open-source, ONNX-exportable, embeds easily in Python
- Binary decision: speech_probability per chunk (0.0–1.0)
- Threshold-based: if probability > 0.5 → speech; if < 0.5 for 500ms continuously → end of utterance

### The Chunking Math
- Input from MOD-03: 50ms chunks of PCM16 at 16kHz
- Silero processes 30ms chunks at 16kHz = 480 samples per call
- The VAD module must buffer incoming 50ms frames and process them as 30ms sub-chunks

### End-of-Utterance Logic
```
speech_probs = []
for each 30ms chunk:
    p = silero.process(chunk)
    speech_probs.append(p)

    # Sliding window: if last 500ms (16-17 chunks) all below 0.5
    if all(p < THRESHOLD for p in speech_probs[-17:]):
        emit END_OF_UTTERANCE
        reset buffer
```

### Interface Contract (IC-07)
```python
def process_chunk(audio_bytes: bytes, sample_rate: int = 16000) -> float:
    """Returns speech probability 0.0-1.0 for the 30ms chunk."""

def is_end_of_utterance(history: list[float], silence_ms: int = 500) -> bool:
    """Returns True if sustained silence detected, triggering flush."""
```

---

## Files to Create

```
services/orchestrator/
└── vad/
    ├── __init__.py
    ├── silero_vad.py       ← Core VAD wrapper
    ├── utterance_buffer.py ← Audio buffer + EOT logic
    └── models/             ← Silero ONNX model file (downloaded on first run)
```

---

## Implementation Tasks

- [ ] **T1** — Add to `services/orchestrator/requirements.txt`:
  ```
  onnxruntime>=1.18.0
  numpy>=1.26.0
  ```

- [ ] **T2** — Create `services/orchestrator/vad/silero_vad.py`:
  ```python
  import numpy as np
  import onnxruntime as ort
  from pathlib import Path
  import urllib.request

  MODEL_URL = "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx"
  MODEL_PATH = Path(__file__).parent / "models" / "silero_vad.onnx"

  class SileroVAD:
      def __init__(self, threshold: float = 0.5, sample_rate: int = 16000):
          self.threshold = threshold
          self.sample_rate = sample_rate
          self._download_model_if_needed()
          self.session = ort.InferenceSession(str(MODEL_PATH))
          self._reset_state()

      def _download_model_if_needed(self):
          MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
          if not MODEL_PATH.exists():
              urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)

      def _reset_state(self):
          self._h = np.zeros((2, 1, 64), dtype=np.float32)
          self._c = np.zeros((2, 1, 64), dtype=np.float32)

      def process_chunk(self, audio_bytes: bytes, sample_rate: int = 16000) -> float:
          """Process 30ms chunk (480 samples at 16kHz), returns speech probability."""
          audio = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
          # Silero expects exactly 512 samples at 16kHz or 256 at 8kHz
          # Pad or trim to 512 samples
          if len(audio) < 512:
              audio = np.pad(audio, (0, 512 - len(audio)))
          audio = audio[:512].reshape(1, -1)

          inputs = {
              'input': audio,
              'sr': np.array(sample_rate, dtype=np.int64),
              'h': self._h,
              'c': self._c
          }
          out, self._h, self._c = self.session.run(None, inputs)
          return float(out[0][0])

      def reset(self):
          self._reset_state()
  ```

- [ ] **T3** — Create `services/orchestrator/vad/utterance_buffer.py`:
  ```python
  from collections import deque
  import numpy as np
  from .silero_vad import SileroVAD

  class UtteranceBuffer:
      def __init__(self, 
                   silence_threshold_ms: int = 500,
                   speech_threshold: float = 0.5,
                   sample_rate: int = 16000,
                   chunk_ms: int = 30):
          self.silence_threshold_ms = silence_threshold_ms
          self.speech_threshold = speech_threshold
          self.sample_rate = sample_rate
          self.chunk_ms = chunk_ms
          self.vad = SileroVAD(threshold=speech_threshold)
          
          self._audio_buffer: list[bytes] = []
          self._prob_history: deque[float] = deque(maxlen=100)
          self._chunks_for_silence = silence_threshold_ms // chunk_ms

      def ingest(self, pcm16_bytes: bytes) -> tuple[float, bool]:
          """
          Feed 30ms PCM16 chunk. 
          Returns (speech_probability, is_end_of_utterance).
          """
          prob = self.vad.process_chunk(pcm16_bytes)
          self._prob_history.append(prob)
          
          if prob >= self.speech_threshold:
              self._audio_buffer.append(pcm16_bytes)
          
          eou = self._is_end_of_utterance()
          return prob, eou

      def _is_end_of_utterance(self) -> bool:
          if len(self._prob_history) < self._chunks_for_silence:
              return False
          recent = list(self._prob_history)[-self._chunks_for_silence:]
          # Only trigger if we've seen some speech before this silence
          has_prior_speech = any(p >= self.speech_threshold for p in list(self._prob_history)[:-self._chunks_for_silence])
          return has_prior_speech and all(p < self.speech_threshold for p in recent)

      def flush(self) -> bytes:
          """Returns and clears the accumulated audio buffer."""
          if not self._audio_buffer:
              return b''
          result = b''.join(self._audio_buffer)
          self._audio_buffer.clear()
          self._prob_history.clear()
          self.vad.reset()
          return result
  ```

- [ ] **T4** — Create `services/orchestrator/vad/__init__.py` exporting `SileroVAD` and `UtteranceBuffer`.

- [ ] **T5** — Write a standalone test script `tests/vad/test_vad.py`:
  - Generates 2 seconds of synthetic speech (sine wave at 440Hz) + 1 second silence
  - Feeds it through `UtteranceBuffer` in 30ms chunks
  - Asserts EOT is triggered after the silence period
  - Prints speech probability trace

- [ ] **T6** — Handle the 50ms→30ms rechunking: since MOD-03 sends 50ms chunks (800 bytes) and Silero needs 30ms (480 bytes at 16kHz → 960 bytes at 32-bit float, but we use PCM16 so 480*2=960 bytes per 30ms), add a rechunker:
  - In `utterance_buffer.py` add `ingest_50ms(pcm16_bytes: bytes)` that splits the 50ms chunk into sub-chunks and calls `ingest()` on each.

- [ ] **T7** — Update `MODULE_STATUS.md`.

---

## Configuration (from .env)

```
VAD_SILENCE_THRESHOLD_MS=500   # ms of silence to trigger EOT
VAD_SPEECH_THRESHOLD=0.5       # probability threshold for speech
```

---

## Acceptance Criteria

- [ ] AC1: `SileroVAD.process_chunk()` processes a 30ms chunk in < 1ms (measure with `time.perf_counter()`).
- [ ] AC2: Speech detection test — feeding a sine wave produces probability > 0.7.
- [ ] AC3: Silence detection — feeding zeros produces probability < 0.1.
- [ ] AC4: End-of-utterance triggers exactly once after 500ms of silence following speech.
- [ ] AC5: `UtteranceBuffer.flush()` returns the accumulated speech bytes and resets cleanly.
- [ ] AC6: The Silero ONNX model auto-downloads on first run and caches to `models/` directory.

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-04 — Voice Activity Detection (Silero VAD)
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- services/orchestrator/vad/ (all Python files)
- tests/vad/test_vad.py

PERFORMANCE: [Xms per 30ms chunk on CPU]
EOT TRIGGER TEST: [PASS/FAIL]

NEXT MODULES UNLOCKED: MOD-08 (Orchestrator can now import vad/)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-08 — Central Orchestrator (FastAPI).

The following modules are complete and ready to integrate:
- MOD-04: VAD module at services/orchestrator/vad/
- MOD-05: Parakeet ASR on ws://localhost:9000/v1/realtime (check MOD-05 status)
- MOD-06: vLLM on http://localhost:8001/v1/chat/completions (check MOD-06 status)
- MOD-07: RAG store at services/orchestrator/rag/ (check MOD-07 status)

Before starting:
1. Read: AGENT_PROTOCOL.md
2. Read: INTERFACES.md (ALL interface contracts — IC-01 through IC-07)
3. Read: modules/MOD-08_orchestrator.md

Complete all tasks, meet acceptance criteria, output the Handoff Prompt.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
