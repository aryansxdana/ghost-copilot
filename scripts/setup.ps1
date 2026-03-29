# scripts/setup.ps1 — GhostCopilot first-time setup (Windows)
# Run once after cloning: .\scripts\setup.ps1

$ErrorActionPreference = "Stop"

function Info  { param($msg) Write-Host "[setup] $msg" -ForegroundColor Green }
function Warn  { param($msg) Write-Host "[warn]  $msg" -ForegroundColor Yellow }
function Fatal { param($msg) Write-Host "[error] $msg" -ForegroundColor Red; exit 1 }

Info "GhostCopilot Setup — Windows"
Write-Host "──────────────────────────────────────"

# ── 1. Check Node.js ────────────────────────────────────────
try {
    $nodeVer = node --version
    Info "Node.js: $nodeVer"
} catch {
    Fatal "Node.js not found. Install from https://nodejs.org (v20+)"
}

# ── 2. Check Rust ───────────────────────────────────────────
try {
    $rustVer = rustc --version
    Info "Rust: $rustVer"
} catch {
    Warn "Rust not found. Download from https://rustup.rs and re-run this script."
}

# ── 3. Check Python ─────────────────────────────────────────
try {
    $pyVer = python --version
    Info "Python: $pyVer"
} catch {
    Fatal "Python 3.11+ not found. Install from https://python.org"
}

# ── 4. Check Docker ─────────────────────────────────────────
try {
    $dockerVer = docker --version
    Info "Docker: $dockerVer"
} catch {
    Warn "Docker not found — GPU services (ASR/LLM) won't start."
    Warn "Install Docker Desktop: https://docs.docker.com/desktop/windows/"
}

# ── 5. Install Electron app deps ────────────────────────────
Info "Installing Electron app dependencies..."
Set-Location apps\desktop
npm install
Set-Location ..\..

# ── 6. Check Rust crate ─────────────────────────────────────
Info "Checking Rust audio engine..."
Set-Location crates\audio-engine
cargo check
Set-Location ..\..

# ── 7. Install Python orchestrator deps ─────────────────────
Info "Installing Python orchestrator dependencies..."
Set-Location services\orchestrator
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Set-Location ..\..

# ── 8. Copy env file ────────────────────────────────────────
if (-Not (Test-Path "config\.env")) {
    Copy-Item "config\.env.example" "config\.env"
    Info "Created config\.env from example. Edit it with your settings."
} else {
    Warn "config\.env already exists — skipping."
}

# ── 9. Create data directory ────────────────────────────────
New-Item -ItemType Directory -Force -Path "data" | Out-Null

Info ""
Info "✅ Setup complete! Next steps:"
Write-Host "   1. Edit config\.env with your model preferences"
Write-Host "   2. Start GPU services: docker compose -f docker\docker-compose.full.yml up -d"
Write-Host "   3. Run: cd apps\desktop && npm run dev"
