# Parakeet ASR Service

Local speech recognition for GhostCopilot using NVIDIA Parakeet TDT 0.6B v3.

## Choose Your Path

| | Path A | Path B |
|---|---|---|
| **Hardware** | NVIDIA GPU (8GB+ VRAM) | Apple Silicon or CPU |
| **Framework** | NeMo (Docker) | parakeet.cpp (native) |
| **Setup time** | ~5 min (pull image) | ~10 min (compile) |
| **Latency** | ~27ms / 10s audio | ~80–150ms / 10s audio |

---

## Path A — NVIDIA GPU (Docker)

### Prerequisites
- NVIDIA driver ≥ 525
- CUDA 12.1+
- Docker with `nvidia-container-toolkit`

### Start
```bash
cd services/asr
docker compose up --build -d
```

### Verify
```bash
docker logs ghostcopilot-asr
# Should show "ASR service ready."
```

---

## Path B — Apple Silicon / CPU (parakeet.cpp)

### Setup
```bash
cd services/asr/parakeet_cpp
./setup.sh
```

### Start
```bash
python3 services/asr/parakeet_cpp/server.py
```

---

## Verify (Both Paths)

```python
import asyncio, json, websockets

async def test():
    async with websockets.connect("ws://localhost:9000/v1/realtime") as ws:
        await ws.send(json.dumps({"type": "START_STREAM", "sample_rate": 16000, "channels": 1}))
        # Send 1 second of silence
        await ws.send(bytes(32000))  # 16000 samples × 2 bytes
        await ws.send(json.dumps({"type": "END_STREAM"}))
        msg = await ws.recv()
        print(json.loads(msg))

asyncio.run(test())
```

---

## Interface (IC-02)

`ws://localhost:9000/v1/realtime`

- Send `START_STREAM` JSON → binary PCM16 frames (16kHz mono) → `END_STREAM` JSON
- Receive `PARTIAL` (streaming) and `FINAL` JSON responses
- `FINAL` contains `text`, `words` (with timestamps), `speaker`

Expected latency for 10s audio: **< 500ms** (NVIDIA GPU: ~30ms, Apple M-series: ~150ms)
