#!/usr/bin/env bash
# setup.sh — Build parakeet.cpp for Apple Silicon (or Linux/CPU)
# Provides Path B ASR for GhostCopilot when no NVIDIA GPU is available.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Cloning parakeet.cpp …"
if [ ! -d "$SCRIPT_DIR/parakeet.cpp" ]; then
  git clone https://github.com/Frikallo/parakeet.cpp.git "$SCRIPT_DIR/parakeet.cpp"
fi

cd "$SCRIPT_DIR/parakeet.cpp"

echo "==> Building (Metal acceleration on Apple Silicon) …"
mkdir -p build && cd build

# Enable Metal on macOS, CUDA on Linux if available
if [[ "$(uname)" == "Darwin" ]]; then
  cmake .. -DGGML_METAL=ON -DCMAKE_BUILD_TYPE=Release
else
  cmake .. -DGGML_CUDA=OFF -DCMAKE_BUILD_TYPE=Release
fi

make -j"$(sysctl -n hw.logicalcpu 2>/dev/null || nproc)"

echo "==> Downloading Parakeet TDT 0.6B v3 GGUF weights …"
cd "$SCRIPT_DIR/parakeet.cpp"
python3 -m pip install huggingface_hub --quiet
python3 - <<'PYEOF'
from huggingface_hub import hf_hub_download
import shutil, pathlib

dest = pathlib.Path("models")
dest.mkdir(exist_ok=True)
path = hf_hub_download(
    repo_id="Frikallo/parakeet-tdt-0.6b-v3-GGUF",
    filename="parakeet-tdt-0.6b-v3-Q8_0.gguf",
    local_dir=str(dest),
)
print(f"Model downloaded to: {path}")
PYEOF

echo "==> parakeet.cpp ready."
echo "    Binary:  $SCRIPT_DIR/parakeet.cpp/build/parakeet"
echo "    Model:   $SCRIPT_DIR/parakeet.cpp/models/parakeet-tdt-0.6b-v3-Q8_0.gguf"
echo ""
echo "    Start the WebSocket server with:"
echo "    python3 $SCRIPT_DIR/server.py"
