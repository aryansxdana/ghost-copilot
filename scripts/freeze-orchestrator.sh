#!/usr/bin/env bash
# scripts/freeze-orchestrator.sh
# Freezes the Python orchestrator into a self-contained binary via PyInstaller.
# Output lands in apps/desktop/resources/ghostcopilot-orchestrator/
#
# Run from repo root: bash scripts/freeze-orchestrator.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ORCH_DIR="$REPO_ROOT/services/orchestrator"
OUT_DIR="$REPO_ROOT/apps/desktop/resources"

echo "=== GhostCopilot: Freezing Python Orchestrator ==="
echo "Source : $ORCH_DIR"
echo "Output : $OUT_DIR/ghostcopilot-orchestrator"
echo ""

cd "$ORCH_DIR"

# Ensure PyInstaller is available
pip install --quiet pyinstaller

# Clean prior build artefacts
rm -rf build dist ghostcopilot-orchestrator.spec

pyinstaller \
  --onedir \
  --name ghostcopilot-orchestrator \
  --clean \
  --noconfirm \
  \
  `# Bundle model assets` \
  --add-data "vad/models:vad/models" \
  --add-data "prompts:prompts" \
  \
  `# uvicorn hidden imports (not auto-detected)` \
  --hidden-import uvicorn.logging \
  --hidden-import uvicorn.loops \
  --hidden-import uvicorn.loops.auto \
  --hidden-import uvicorn.protocols \
  --hidden-import uvicorn.protocols.http \
  --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.websockets \
  --hidden-import uvicorn.protocols.websockets.auto \
  --hidden-import uvicorn.lifespan \
  --hidden-import uvicorn.lifespan.on \
  \
  `# FastAPI / pydantic hidden imports` \
  --hidden-import pydantic.v1 \
  --hidden-import fastapi.middleware.cors \
  \
  `# sqlite-vec` \
  --hidden-import sqlite_vec \
  \
  main.py

echo ""
echo "Copying frozen binary to resources directory..."
mkdir -p "$OUT_DIR"
rm -rf "$OUT_DIR/ghostcopilot-orchestrator"
cp -r dist/ghostcopilot-orchestrator "$OUT_DIR/"

echo ""
echo "✅ Orchestrator frozen → $OUT_DIR/ghostcopilot-orchestrator"
echo "   Binary size: $(du -sh "$OUT_DIR/ghostcopilot-orchestrator" | cut -f1)"
