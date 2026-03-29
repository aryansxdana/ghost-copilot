# parakeet.cpp — Apple Silicon / CPU Path

Path B for GhostCopilot ASR when no NVIDIA GPU is available.

## Setup

```bash
cd services/asr/parakeet_cpp
chmod +x setup.sh
./setup.sh
```

This will:
1. Clone `parakeet.cpp` from GitHub
2. Build it with Metal acceleration (Apple Silicon) or CPU (Linux)
3. Download the `parakeet-tdt-0.6b-v3-Q8_0.gguf` weights (~600MB)

## Start

```bash
python3 server.py
# or with custom paths:
python3 server.py --binary ./parakeet.cpp/build/parakeet --model ./parakeet.cpp/models/parakeet-tdt-0.6b-v3-Q8_0.gguf
```

## Requirements

```
pip install websockets numpy huggingface_hub
```

## Protocol

Identical to Path A — implements IC-02:
- `ws://localhost:9000/v1/realtime`
- Send: `START_STREAM` JSON → binary PCM16 frames → `END_STREAM` JSON
- Receive: `FINAL` JSON with transcript
