# MOD-05: Parakeet ASR Service

## Module Identity
- **ID:** MOD-05
- **Status:** NOT_STARTED
- **Dependencies:** MOD-00 (Docker available, directory structure)
- **Dependents:** MOD-08 (orchestrator sends audio here, receives transcripts)

## Mission
Deploy the NVIDIA Parakeet TDT 0.6B v3 model as a local WebSocket ASR service on `ws://localhost:9000/v1/realtime`. The service accepts binary PCM16 audio and streams back JSON transcripts.

Two deployment paths depending on hardware:
- **Path A (NVIDIA GPU):** Docker container running NVIDIA NeMo framework
- **Path B (Apple Silicon / CPU):** parakeet.cpp compiled natively with Metal acceleration

---

## Context (Self-Contained)

### Why Parakeet TDT?
- **Non-autoregressive**: Token-and-Duration Transducer jointly predicts token + duration → skips blank frames → no sequential decoding bottleneck
- **RTFx > 3000**: Processes 1 hour of audio in ~18-30 seconds
- **27ms per 10s chunk**: vs Whisper's 150-500ms
- **Lower WER**: 6.32% vs Whisper's 7.44%
- **Native streaming**: Built for streaming mode with intermediate partial results

### Architecture
```
Orchestrator                    Parakeet Service
     │                               │
     │── START_STREAM JSON ─────────>│
     │── Binary PCM16 frames ────────>│ FastConformer encoder
     │                               │ TDT decoder
     │<─── PARTIAL JSON ─────────────│ (intermediate results)
     │<─── FINAL JSON ───────────────│ (complete utterance)
     │── END_STREAM JSON ────────────>│
```

### Interface Contract (IC-02)
WebSocket at `ws://localhost:9000/v1/realtime`

Incoming (binary audio):
```
[BINARY: PCM16 bytes at 16kHz mono]
```
Incoming (control, JSON):
```json
{ "type": "START_STREAM", "sample_rate": 16000, "channels": 1 }
{ "type": "END_STREAM" }
```

Outgoing (JSON):
```json
{ "type": "PARTIAL", "text": "can you explain", "start_ms": 0, "end_ms": 800 }
{ "type": "FINAL", "text": "can you explain how binary search works?",
  "words": [{"word": "can", "start_ms": 0, "end_ms": 150}],
  "speaker": "system" }
```

---

## Files to Create

```
services/asr/
├── docker-compose.yml         ← Path A: NVIDIA Docker
├── Dockerfile                 ← Path A: NeMo-based image
├── server.py                  ← Path A: WebSocket server wrapping NeMo
├── requirements.txt           ← Path A: Python dependencies
├── parakeet_cpp/              ← Path B: Apple Silicon
│   ├── setup.sh               ← Clones and builds parakeet.cpp
│   ├── server.py              ← WebSocket bridge for parakeet.cpp binary
│   └── README.md
└── README.md                  ← How to choose and start Path A or B
```

---

## Implementation Tasks

### Path A: NVIDIA GPU (Docker/NeMo)

- [ ] **T1** — Create `services/asr/Dockerfile`:
  ```dockerfile
  FROM nvcr.io/nvidia/nemo:24.05
  WORKDIR /app
  COPY requirements.txt .
  RUN pip install -r requirements.txt
  COPY server.py .
  EXPOSE 9000
  CMD ["python", "server.py"]
  ```

- [ ] **T2** — Create `services/asr/requirements.txt`:
  ```
  websockets>=12.0
  numpy>=1.26.0
  nemo_toolkit[asr]>=1.23.0
  ```

- [ ] **T3** — Create `services/asr/server.py` — the WebSocket server:
  ```python
  import asyncio, json, websockets, numpy as np
  import nemo.collections.asr as nemo_asr

  model = nemo_asr.models.ASRModel.from_pretrained("nvidia/parakeet-tdt-0.6b-v3")
  model.eval()

  async def handle_client(websocket):
      audio_buffer = []
      async for message in websocket:
          if isinstance(message, bytes):
              audio_buffer.append(message)
          elif isinstance(message, str):
              data = json.loads(message)
              if data["type"] == "END_STREAM" and audio_buffer:
                  # Concatenate all audio, transcribe
                  pcm = np.frombuffer(b''.join(audio_buffer), dtype=np.int16).astype(np.float32) / 32768.0
                  result = model.transcribe([pcm], batch_size=1)
                  await websocket.send(json.dumps({
                      "type": "FINAL",
                      "text": result[0],
                      "words": [],
                      "speaker": "unknown"
                  }))
                  audio_buffer.clear()

  async def main():
      async with websockets.serve(handle_client, "0.0.0.0", 9000):
          await asyncio.Future()

  if __name__ == "__main__":
      asyncio.run(main())
  ```

- [ ] **T4** — Create `services/asr/docker-compose.yml`:
  ```yaml
  version: '3.8'
  services:
    parakeet-asr:
      build: .
      ports:
        - "9000:9000"
      deploy:
        resources:
          reservations:
            devices:
              - driver: nvidia
                count: 1
                capabilities: [gpu]
      restart: unless-stopped
  ```

### Path B: Apple Silicon / CPU (parakeet.cpp)

- [ ] **T5** — Create `services/asr/parakeet_cpp/setup.sh`:
  ```bash
  #!/bin/bash
  git clone https://github.com/Frikallo/parakeet.cpp.git
  cd parakeet.cpp
  mkdir build && cd build
  cmake .. -DGGML_METAL=ON
  make -j$(nproc)
  # Download model weights
  python3 ../download_model.py --model parakeet-tdt-0.6b-v3
  echo "parakeet.cpp built successfully"
  ```

- [ ] **T6** — Create `services/asr/parakeet_cpp/server.py` — WebSocket bridge that spawns parakeet.cpp binary as a subprocess and wraps it:
  - Receives binary audio from WebSocket clients
  - Pipes audio to parakeet.cpp stdin
  - Reads transcript from stdout
  - Returns JSON responses matching IC-02 format

- [ ] **T7** — Update `docker/docker-compose.full.yml` to include the ASR service (Path A).

- [ ] **T8** — Create `services/asr/README.md` documenting:
  - How to detect which path to use: `nvidia-smi` present? → Path A. Apple Silicon? → Path B.
  - Exact commands to start each path
  - How to verify the service is running (send test audio)

- [ ] **T9** — Write a test script `tests/asr/test_asr.py`:
  - Generates a 5-second sine wave audio (mock speech)
  - Connects to ws://localhost:9000/v1/realtime
  - Sends audio, receives transcript
  - Measures round-trip latency, asserts < 500ms

- [ ] **T10** — Update `MODULE_STATUS.md`.

---

## Acceptance Criteria

- [ ] AC1: Service starts and accepts WebSocket connections on port 9000.
- [ ] AC2: Sending 5 seconds of clear speech audio returns a FINAL JSON message with non-empty `text`.
- [ ] AC3: Latency from END_STREAM to FINAL response is < 500ms for a 10-second audio chunk.
- [ ] AC4: Service recovers gracefully after a client disconnect — next connection works normally.
- [ ] AC5: Both Path A (Docker test) and Path B (parakeet.cpp test) are documented and tested on their respective platforms.

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-05 — Parakeet ASR Service
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- services/asr/ (Dockerfile, server.py, docker-compose.yml)
- services/asr/parakeet_cpp/ (setup.sh, server.py)
- tests/asr/test_asr.py

LATENCY MEASURED: [Xms for 10s audio chunk]
PLATFORM TESTED: [NVIDIA GPU / Apple Silicon / CPU]

NEXT MODULES UNLOCKED: MOD-08 (needs this service running at port 9000)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
You are working on GhostCopilot (Stealth AI Interview Copilot).
If MOD-06 (LLM Inference) and MOD-07 (RAG Store) are also DONE,
proceed to MOD-08 — Central Orchestrator.

Otherwise, wait for MOD-06 and MOD-07 to complete,
then trigger MOD-08 with this instruction:

"Your assignment is MOD-08 — Central Orchestrator (FastAPI).
MOD-04, MOD-05, MOD-06, MOD-07 are all complete.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-08_orchestrator.md
Complete all tasks and output the Handoff Prompt."
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
