#!/usr/bin/env bash
# build-audio-engine.sh — Build the Rust audio capture engine and copy binary to bin/
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
CRATE_DIR="$PROJECT_ROOT/crates/audio-engine"
BIN_DIR="$PROJECT_ROOT/bin"

echo "==> Building audio-engine (release)..."
cd "$CRATE_DIR"
cargo build --release

mkdir -p "$BIN_DIR"

# Detect platform binary name
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" || "$OS" == "Windows_NT" ]]; then
  SRC="$CRATE_DIR/target/release/audio-engine.exe"
  DST="$BIN_DIR/audio-engine.exe"
else
  SRC="$CRATE_DIR/target/release/audio-engine"
  DST="$BIN_DIR/audio-engine"
fi

cp "$SRC" "$DST"
echo "==> Binary copied to $DST"
echo "==> Done."
