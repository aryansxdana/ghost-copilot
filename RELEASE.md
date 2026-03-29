# GhostCopilot — Release Process

> Follow this checklist for every release. All steps are mandatory before tagging.

---

## Prerequisites

| Tool | Min Version | Check |
|------|-------------|-------|
| Node.js | 20.x | `node --version` |
| Rust | 1.78+ | `rustc --version` |
| Python | 3.11+ | `python3 --version` |
| Docker | 24+ | `docker --version` (GPU path only) |
| Ollama | latest | `ollama --version` (managed path) |

---

## Step 1 — Run All Tests

```bash
# Start all backend services first
docker compose -f docker/docker-compose.full.yml up -d

# Generate test fixtures if not present
python3 tests/fixtures/generate_fixtures.py

# Run integration + latency suite
cd services/orchestrator
pytest ../../tests/integration/ -v --tb=short

# Latency report (separate timing context for accuracy)
python3 ../../tests/integration/generate_report.py
```

All AC targets in `tests/LATENCY_REPORT.md` must be met before proceeding.

---

## Step 2 — Build

### macOS / Linux
```bash
bash scripts/build-all.sh
```

### Windows (PowerShell as Admin)
```powershell
.\scripts\build-all.ps1
```

Output installers land in `dist/`:
- `GhostCopilot-<version>-mac.dmg` (universal: x64 + arm64)
- `GhostCopilot-Setup-<version>.exe` (Windows x64 NSIS)
- `GhostCopilot-<version>.AppImage` (Linux x64)

---

## Step 3 — Smoke Test the Installers

Test on **clean VMs** (not your dev machine — clean = no project files or existing Python envs).

### macOS 14 (Sonoma) VM
1. Mount DMG, drag to Applications
2. Launch — first-run wizard should appear
3. Wizard detects hardware and recommends correct LLM tier
4. Download models (or mock with pre-seeded `~/.ollama/models/`)
5. Services start, all green checkmarks
6. Start a Zoom call (or OBS recording), verify overlay is **not visible** in capture
7. Ask a coding question via microphone → AI hint appears in < 1s
8. Test all hotkeys (`Ctrl+Shift+G`, `H`, `J`, `K`, `L`, `;`)
9. Quit app → verify no orphaned `ghostcopilot-orchestrator` processes

### Windows 11 VM
Same flow using `.exe` installer.
After install, verify GhostCopilot is in `Add/Remove Programs`.
Uninstall → verify all files removed (AC6).

### Linux (Ubuntu 24.04) VM
1. `chmod +x GhostCopilot-*.AppImage && ./GhostCopilot-*.AppImage`
2. Note: stealth mode **not available** on Linux (expected — document in release notes)
3. Verify all other features function

---

## Step 4 — Version Bump

```bash
# Bump version in the three places that track it:
# 1. apps/desktop/package.json → "version"
# 2. services/orchestrator/main.py → version="0.x.0" in FastAPI constructor
# 3. PROJECT_MANAGEMENT.md → Version History table
```

---

## Step 5 — Tag and Push

```bash
git add -A
git commit -m "chore: release v0.1.0"
git tag v0.1.0
git push origin main --tags
```

---

## Step 6 — GitHub Release

1. Go to **GitHub → Releases → Draft a new release**
2. Select tag `v0.1.0`
3. Attach all three installer files from `dist/`
4. Write release notes covering:
   - New features / modules completed
   - Known limitations (Linux stealth, VRAM requirements)
   - Upgrade instructions
5. Publish release → `electron-updater` will auto-detect it for existing installs

---

## Known Limitations (document in every release)

| Limitation | Affected Platform | Workaround |
|------------|------------------|------------|
| `setContentProtection` not supported | Linux | None — overlay visible in recordings |
| Zoom raw-buffer capture bypass | macOS | Enable "Advanced capture with window filtering" in Zoom |
| Vision mode requires 16GB+ VRAM | All | Disable vision in `config/.env` (`VISION_ENABLED=false`) |
| LLM cold-start ~20s on first launch | All | Model stays warm for session duration |

---

## Version History

| Version | Date | Modules | Notes |
|---------|------|---------|-------|
| 0.1.0 | 2026-03-29 | MOD-00 → MOD-14 | Initial release — full pipeline |
