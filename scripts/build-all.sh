#!/usr/bin/env bash
# scripts/build-all.sh
# Full GhostCopilot release build pipeline (macOS / Linux).
#
# Usage (from repo root):
#   bash scripts/build-all.sh
#
# Produces:
#   dist/GhostCopilot-<version>-mac.dmg        (if on macOS)
#   dist/GhostCopilot-<version>.AppImage        (if on Linux)
#   dist/GhostCopilot-Setup-<version>.exe       (cross-build, needs wine)

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
step() { echo -e "\n${GREEN}[$1]${NC} $2"; }
warn() { echo -e "${YELLOW}[warn]${NC}  $1"; }

step "0/5" "Pre-flight checks"
for cmd in node cargo python3 docker; do
  command -v "$cmd" &>/dev/null \
    && echo "  ✅ $cmd: $(command -v $cmd)" \
    || warn "$cmd not found — some steps may fail"
done

# ── GAP-05: ensure production env is set ────────────────────
export GHOST_ENV=production

# ── Step 1: Rust audio engine ────────────────────────────────
step "1/5" "Building Rust audio engine (release)…"
cd crates/audio-engine
cargo build --release
mkdir -p "$REPO_ROOT/bin"
if [[ "$(uname)" == "Darwin" ]]; then
  cp target/release/audio-engine "$REPO_ROOT/bin/audio-engine"
else
  cp target/release/audio-engine "$REPO_ROOT/bin/audio-engine"
fi
echo "  ✅ Binary: bin/audio-engine ($(du -sh "$REPO_ROOT/bin/audio-engine" | cut -f1))"
cd "$REPO_ROOT"

# ── Step 2: freeze Python orchestrator ──────────────────────
step "2/5" "Freezing Python orchestrator via PyInstaller…"
bash scripts/freeze-orchestrator.sh
echo "  ✅ Frozen orchestrator in apps/desktop/resources/"

# ── Step 3: build Electron renderer ─────────────────────────
step "3/5" "Building Electron app (renderer + main)…"
cd apps/desktop
npm ci --prefer-offline
npm run build
echo "  ✅ Electron build complete (dist/)"

# ── Step 4: package with electron-builder ───────────────────
step "4/5" "Packaging installer with electron-builder…"
npx electron-builder --config electron-builder.config.js
cd "$REPO_ROOT"

# ── Step 5: verify output ────────────────────────────────────
step "5/5" "Verifying output artefacts…"
ls -lh dist/*.dmg dist/*.AppImage dist/*.exe 2>/dev/null || true

echo ""
echo -e "${GREEN}=== Build complete! ===${NC}"
echo "Installers are in: $REPO_ROOT/dist/"
echo ""
echo "Next steps:"
echo "  1. Test on a clean macOS 14 VM (mount the .dmg)"
echo "  2. Test on a clean Windows 11 VM (run the .exe)"
echo "  3. Tag the release: git tag v$(node -p "require('./apps/desktop/package.json').version")"
echo "  4. See RELEASE.md for full checklist"
