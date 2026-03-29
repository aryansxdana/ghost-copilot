#!/usr/bin/env bash
# start_vllm.sh — Start the vLLM inference server with auto-selected model.
# Runs on Linux/macOS with an NVIDIA GPU.
# For Apple Silicon, use mlx_lm.server instead (see README.md).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Detecting hardware…"
CFG=$(python3 "$SCRIPT_DIR/model_selector.py")

MODEL_ID=$(echo "$CFG" | python3 -c "import sys,json; print(json.load(sys.stdin)['model_id'])")
ALIAS=$(echo    "$CFG" | python3 -c "import sys,json; print(json.load(sys.stdin)['alias'])")
QUANT=$(echo    "$CFG" | python3 -c "import sys,json; print(json.load(sys.stdin)['quantization'])")
BACKEND=$(echo  "$CFG" | python3 -c "import sys,json; print(json.load(sys.stdin)['backend'])")
NOTES=$(echo    "$CFG" | python3 -c "import sys,json; print(json.load(sys.stdin)['notes'])")

echo "==> $NOTES"

if [[ "$BACKEND" == "mlx" ]]; then
  echo "==> Apple Silicon detected — use start_vllm.sh is not needed."
  echo "    Run instead:  mlx_lm.server --model $MODEL_ID --port 8001 --host 0.0.0.0"
  exit 0
fi

echo "==> Starting vLLM: model=$MODEL_ID  alias=$ALIAS  quant=$QUANT"

python -m vllm.entrypoints.openai.api_server \
  --model          "$MODEL_ID"  \
  --served-model-name "$ALIAS"  \
  --quantization   "$QUANT"     \
  --port           8001          \
  --host           0.0.0.0       \
  --max-model-len  32768         \
  --gpu-memory-utilization 0.90  \
  --enable-prefix-caching        \
  --disable-log-requests
