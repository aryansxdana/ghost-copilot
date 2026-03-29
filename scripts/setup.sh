#!/usr/bin/env bash
# scripts/setup.sh — GhostCopilot first-time setup (macOS / Linux)
# Run once after cloning: bash scripts/setup.sh

set -euo pipefail

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

info()  { echo -e "${GREEN}[setup]${NC} $1"; }
warn()  { echo -e "${YELLOW}[warn]${NC}  $1"; }
error() { echo -e "${RED}[error]${NC} $1"; exit 1; }

info "GhostCopilot Setup — macOS / Linux"
echo "──────────────────────────────────────"

# ── 1. Check Node.js ────────────────────────────────────────
if ! command -v node &>/dev/null; then
  error "Node.js not found. Install from https://nodejs.org (v20+)"
fi
NODE_VER=$(node -e "process.exit(parseInt(process.version.slice(1)) < 20 ? 1 : 0)" 2>&1 || true)
info "Node.js: $(node --version)"

# ── 2. Check Rust ───────────────────────────────────────────
if ! command -v cargo &>/dev/null; then
  warn "Rust not found. Installing via rustup..."
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
  source "$HOME/.cargo/env"
fi
info "Rust: $(rustc --version)"

# ── 3. Check Python ─────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
  error "Python 3.11+ not found. Install from https://python.org"
fi
info "Python: $(python3 --version)"

# ── 4. Check Docker ─────────────────────────────────────────
if ! command -v docker &>/dev/null; then
  warn "Docker not found — GPU services (ASR/LLM) won't start."
  warn "Install Docker: https://docs.docker.com/get-docker/"
else
  info "Docker: $(docker --version)"
fi

# ── 5. Install Electron app deps ────────────────────────────
info "Installing Electron app dependencies..."
cd apps/desktop && npm install && cd ../..

# ── 6. Build Rust audio engine ──────────────────────────────
info "Checking Rust audio engine..."
cd crates/audio-engine && cargo check && cd ../..

# ── 7. Install Python orchestrator deps ─────────────────────
info "Installing Python orchestrator dependencies..."
cd services/orchestrator
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
cd ../..

# ── 8. Copy env file ────────────────────────────────────────
if [ ! -f config/.env ]; then
  cp config/.env.example config/.env
  info "Created config/.env from example. Edit it with your settings."
else
  warn "config/.env already exists — skipping."
fi

# ── 9. Create data directory ────────────────────────────────
mkdir -p data

# ── 10. Detect platform & advise on models ──────────────────
if [[ "$(uname)" == "Darwin" ]] && [[ "$(uname -m)" == "arm64" ]]; then
  info "Apple Silicon detected → ASR: parakeet.cpp (Metal), LLM: Ollama"
  info "Run: brew install ollama && ollama pull qwen3:8b"
else
  info "x86-64 detected → GPU services via Docker recommended."
  if command -v docker &>/dev/null; then
    info "To start GPU services: docker compose -f docker/docker-compose.full.yml up -d"
  fi
fi

echo ""
info "✅ Setup complete! Next steps:"
echo "   1. Edit config/.env with your model preferences"
echo "   2. Start GPU services (Docker) or Ollama"
echo "   3. Run: cd apps/desktop && npm run dev"
