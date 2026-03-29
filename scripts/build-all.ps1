# scripts/build-all.ps1
# Full GhostCopilot release build pipeline (Windows).
#
# Usage (from repo root, in PowerShell):
#   .\scripts\build-all.ps1
#
# Produces:
#   dist\GhostCopilot-Setup-<version>.exe   (NSIS installer, x64)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

function Step  { param($n, $msg) Write-Host "`n[$n] $msg" -ForegroundColor Green }
function Warn  { param($msg)     Write-Host "[warn]  $msg" -ForegroundColor Yellow }
function Fatal { param($msg)     Write-Host "[error] $msg" -ForegroundColor Red; exit 1 }

Set-Location $RepoRoot

Step "0/5" "Pre-flight checks"
foreach ($cmd in @("node", "cargo", "python")) {
    try   { $loc = Get-Command $cmd -ErrorAction Stop; Write-Host "  OK $cmd : $($loc.Source)" }
    catch { Warn "$cmd not found — some steps may fail" }
}

# GAP-05: production env
$env:GHOST_ENV = "production"

# ── Step 1: Rust audio engine ────────────────────────────────
Step "1/5" "Building Rust audio engine (release)..."
Set-Location crates\audio-engine
cargo build --release
New-Item -ItemType Directory -Force -Path "$RepoRoot\bin" | Out-Null
Copy-Item "target\release\audio-engine.exe" "$RepoRoot\bin\audio-engine.exe" -Force
Write-Host "  OK Binary: bin\audio-engine.exe"
Set-Location $RepoRoot

# ── Step 2: freeze Python orchestrator ──────────────────────
Step "2/5" "Freezing Python orchestrator via PyInstaller..."
Set-Location services\orchestrator
pip install --quiet pyinstaller
pyinstaller `
    --onedir `
    --name ghostcopilot-orchestrator `
    --clean --noconfirm `
    --add-data "vad\models;vad\models" `
    --add-data "prompts;prompts" `
    --hidden-import uvicorn.logging `
    --hidden-import uvicorn.loops `
    --hidden-import uvicorn.loops.auto `
    --hidden-import uvicorn.protocols `
    --hidden-import uvicorn.protocols.http `
    --hidden-import uvicorn.protocols.http.auto `
    --hidden-import uvicorn.protocols.websockets `
    --hidden-import uvicorn.protocols.websockets.auto `
    --hidden-import uvicorn.lifespan `
    --hidden-import uvicorn.lifespan.on `
    --hidden-import pydantic.v1 `
    --hidden-import fastapi.middleware.cors `
    --hidden-import sqlite_vec `
    main.py

$destDir = "$RepoRoot\apps\desktop\resources\ghostcopilot-orchestrator"
if (Test-Path $destDir) { Remove-Item $destDir -Recurse -Force }
Copy-Item "dist\ghostcopilot-orchestrator" $destDir -Recurse
Write-Host "  OK Frozen orchestrator in apps\desktop\resources\"
Set-Location $RepoRoot

# ── Step 3: build Electron app ──────────────────────────────
Step "3/5" "Building Electron app..."
Set-Location apps\desktop
npm ci --prefer-offline
npm run build
Write-Host "  OK Electron build complete"

# ── Step 4: package installer ───────────────────────────────
Step "4/5" "Packaging installer with electron-builder..."
npx electron-builder --config electron-builder.config.js --win
Set-Location $RepoRoot

# ── Step 5: verify output ────────────────────────────────────
Step "5/5" "Verifying output artefacts..."
Get-ChildItem dist\*.exe -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Host "  $($_.Name)  $([math]::Round($_.Length/1MB, 1)) MB"
}

Write-Host ""
Write-Host "=== Build complete! ===" -ForegroundColor Green
Write-Host "Installer is in: $RepoRoot\dist\"
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Test on a clean Windows 11 VM"
Write-Host "  2. See RELEASE.md for full checklist"
