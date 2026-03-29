# MOD-14: Packaging & Distribution

## Module Identity
- **ID:** MOD-14
- **Status:** NOT_STARTED
- **Dependencies:** MOD-13 (ALL tests must pass before packaging)
- **Dependents:** None — this is the final module

## Mission
Package GhostCopilot into a single distributable installer for Windows (.exe) and macOS (.dmg) that bundles the Electron app, the Python orchestrator (as a standalone binary), the audio engine (Rust binary), and a first-run setup wizard that downloads and configures the AI models.

---

## Context (Self-Contained)

### Distribution Challenge
GhostCopilot has 4 runtimes: Electron (Node.js), Python (FastAPI + AI libraries), Rust (audio engine), and Docker services (ASR/LLM). The installer must either:
- **Bundle approach**: Include PyInstaller-frozen Python binary + pre-compiled Rust binary in the Electron package
- **Managed approach**: Ship a setup wizard that installs dependencies and downloads models on first run

The **managed approach** is recommended due to model file sizes (8B parameter models = 4-8GB).

### What Gets Bundled
```
GhostCopilot.dmg / GhostCopilot-Setup.exe
├── Electron app (self-contained, ~150MB)
│   └── Rust audio-engine binary (embedded as resource)
├── Python orchestrator binary (PyInstaller, ~200MB)
│   └── VAD model (silero_vad.onnx, ~2MB — bundled)
│   └── Embedding model (nomic-embed, ~90MB — bundled)
└── setup-wizard runs on first launch:
    ├── Checks for Docker or downloads Ollama
    ├── Pulls LLM model (4-8GB, shown with progress bar)
    └── Pulls ASR model (1.2GB, shown with progress bar)
```

---

## Files to Create

```
apps/desktop/
├── electron-builder.config.js   ← electron-builder packaging config
└── src/renderer/components/
    └── SetupWizard.tsx           ← First-run model download UI

scripts/
├── build-all.sh                 ← Full build pipeline
├── build-all.ps1
├── freeze-orchestrator.sh       ← PyInstaller freeze script
└── postinstall.js               ← Post-install model verification

resources/
├── icon.icns                    ← macOS app icon
├── icon.ico                     ← Windows app icon
└── entitlements.mac.plist       ← macOS sandbox entitlements
```

---

## Implementation Tasks

### PyInstaller Freeze

- [ ] **T1** — Create `scripts/freeze-orchestrator.sh`:
  ```bash
  #!/bin/bash
  cd services/orchestrator
  pip install pyinstaller
  pyinstaller \
    --onedir \
    --name ghostcopilot-orchestrator \
    --add-data "vad/models:vad/models" \
    --add-data "prompts:prompts" \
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
    main.py
  
  # Copy frozen binary to apps/desktop/resources/
  cp -r dist/ghostcopilot-orchestrator ../../apps/desktop/resources/
  echo "Orchestrator frozen successfully"
  ```

### Electron Builder Config

- [ ] **T2** — Create `apps/desktop/electron-builder.config.js`:
  ```javascript
  module.exports = {
    appId: "com.ghostcopilot.app",
    productName: "GhostCopilot",
    copyright: "Copyright 2026 GhostCopilot",
    
    directories: {
      output: "../../dist",
      buildResources: "resources"
    },
    
    files: [
      "dist/**/*",
      "resources/**/*",
      "!resources/icon.icns",
      "!resources/icon.ico"
    ],
    
    extraResources: [
      {
        from: "resources/ghostcopilot-orchestrator",
        to: "orchestrator",
        filter: ["**/*"]
      },
      {
        from: "../../bin/audio-engine",
        to: "audio-engine"
      }
    ],
    
    mac: {
      category: "public.app-category.productivity",
      icon: "resources/icon.icns",
      hardenedRuntime: true,
      gatekeeperAssess: false,
      entitlements: "resources/entitlements.mac.plist",
      entitlementsInherit: "resources/entitlements.mac.plist",
      target: [{ target: "dmg", arch: ["x64", "arm64"] }]
    },
    
    win: {
      icon: "resources/icon.ico",
      target: [{ target: "nsis", arch: ["x64"] }]
    },
    
    nsis: {
      oneClick: false,
      allowToChangeInstallationDirectory: true,
      createDesktopShortcut: true,
      createStartMenuShortcut: true
    },
    
    dmg: {
      title: "Install GhostCopilot",
      contents: [
        { x: 130, y: 220 },
        { x: 410, y: 220, type: "link", path: "/Applications" }
      ]
    }
  }
  ```

- [ ] **T3** — Create `resources/entitlements.mac.plist`:
  ```xml
  <?xml version="1.0" encoding="UTF-8"?>
  <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
  <plist version="1.0">
  <dict>
    <key>com.apple.security.cs.allow-jit</key><true/>
    <key>com.apple.security.cs.allow-unsigned-executable-memory</key><true/>
    <key>com.apple.security.device.microphone</key><true/>
    <key>com.apple.security.screen-recording</key><true/>
    <key>com.apple.security.network.client</key><true/>
  </dict>
  </plist>
  ```

### First-Run Setup Wizard

- [ ] **T4** — Create `apps/desktop/src/renderer/components/SetupWizard.tsx`:
  A multi-step wizard shown only on first launch (detect via presence of `~/.ghostcopilot/setup-complete` flag):
  
  **Step 1 — Welcome**: "GhostCopilot needs to download AI models. This is a one-time setup (~5-10GB)."
  
  **Step 2 — Hardware Detection**: Shows detected GPU/RAM, recommends model tier (Qwen3-8B / Mistral / Phi-4-mini).
  
  **Step 3 — Model Download**: Shows download progress bars for:
  - LLM model (e.g., "Downloading Qwen3-8B: 4.2GB / 8.1GB [52%]")
  - ASR model ("Downloading Parakeet TDT 0.6B: 840MB / 1.2GB [70%]")
  
  **Step 4 — Service Start**: Starts the orchestrator and LLM server, shows green checkmarks.
  
  **Step 5 — Ready**: "GhostCopilot is ready. Here are your hotkeys..."

- [ ] **T5** — Add IPC handler for model download in `apps/desktop/src/main/ipc-handlers.ts`:
  ```typescript
  ipcMain.handle('setup:download-models', async (_, modelId: string) => {
    // Use child_process to run: ollama pull modelId
    // Stream progress back via webContents.send('setup:download-progress', percent)
    const proc = spawn('ollama', ['pull', modelId])
    proc.stdout.on('data', (data) => {
      // Parse ollama progress output and send to renderer
      win.webContents.send('setup:download-progress', { model: modelId, output: data.toString() })
    })
    return new Promise((resolve, reject) => {
      proc.on('close', (code) => code === 0 ? resolve(true) : reject(new Error(`ollama pull failed: ${code}`)))
    })
  })
  ```

### Launch Scripts

- [ ] **T6** — Create `apps/desktop/src/main/service-launcher.ts`:
  ```typescript
  import { spawn, ChildProcess } from 'child_process'
  import path from 'path'

  const RESOURCES = process.resourcesPath  // Points to app's resources/ dir in prod

  let orchestratorProc: ChildProcess | null = null

  export function launchOrchestrator(): Promise<void> {
    const binPath = path.join(RESOURCES, 'orchestrator', 'ghostcopilot-orchestrator')
    orchestratorProc = spawn(binPath, [], {
      env: { ...process.env, ORCHESTRATOR_PORT: '8000' }
    })
    
    return new Promise((resolve, reject) => {
      // Poll health endpoint until ready
      const poll = setInterval(async () => {
        try {
          const r = await fetch('http://localhost:8000/health')
          if (r.ok) { clearInterval(poll); resolve() }
        } catch { /* not ready yet */ }
      }, 500)
      setTimeout(() => { clearInterval(poll); reject(new Error('Orchestrator timeout')) }, 30000)
    })
  }

  export function stopOrchestrator() {
    orchestratorProc?.kill()
  }
  ```

### Full Build Script

- [ ] **T7** — Create `scripts/build-all.sh`:
  ```bash
  #!/bin/bash
  set -e
  echo "=== GhostCopilot Full Build ==="
  
  echo "1. Building Rust audio engine..."
  cd crates/audio-engine
  cargo build --release
  mkdir -p ../../bin
  cp target/release/audio-engine ../../bin/
  cd ../..
  
  echo "2. Freezing Python orchestrator..."
  bash scripts/freeze-orchestrator.sh
  
  echo "3. Building Electron app..."
  cd apps/desktop
  npm run build
  npx electron-builder --config electron-builder.config.js
  cd ../..
  
  echo "=== Build complete. Installers in dist/ ==="
  ```

- [ ] **T8** — Create `scripts/build-all.ps1` (Windows equivalent).

- [ ] **T9** — Update `apps/desktop/package.json` with the build scripts and electron-builder config path.

- [ ] **T10** — Document the complete release process in `RELEASE.md`:
  ```markdown
  # Release Process
  
  1. Ensure all tests pass: `pytest tests/integration/`
  2. Run: `bash scripts/build-all.sh`
  3. Test installer on clean Windows 11 VM
  4. Test installer on clean macOS 14 VM
  5. Tag release: git tag v0.1.0
  6. Attach dist/*.dmg and dist/*.exe to GitHub release
  ```

- [ ] **T11** — Update `MODULE_STATUS.md` marking MOD-14 DONE — **PROJECT COMPLETE**.

---

## Acceptance Criteria

- [ ] AC1: Running `bash scripts/build-all.sh` completes without errors.
- [ ] AC2: The generated `.dmg` installer installs GhostCopilot on a clean macOS 14 system.
- [ ] AC3: The generated `.exe` installer installs GhostCopilot on a clean Windows 11 system.
- [ ] AC4: First-run wizard successfully downloads models and starts all services.
- [ ] AC5: After install from the distributable, the full pipeline works end-to-end (audio → hint).
- [ ] AC6: Uninstalling via standard OS uninstall removes all app files (no orphaned Python processes).

---

## ⚡ Final Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 FINAL AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-14 — Packaging & Distribution
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- apps/desktop/electron-builder.config.js
- apps/desktop/src/renderer/components/SetupWizard.tsx
- apps/desktop/src/main/service-launcher.ts
- scripts/build-all.sh + build-all.ps1
- scripts/freeze-orchestrator.sh
- resources/entitlements.mac.plist
- RELEASE.md

INSTALLER TESTED:
- macOS DMG: [PASS/FAIL — version tested]
- Windows EXE: [PASS/FAIL — version tested]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🎉 PROJECT COMPLETE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

GhostCopilot v0.1.0 is fully implemented.

All 15 modules are DONE:
✅ MOD-00 Project Bootstrap
✅ MOD-01 Stealth Window
✅ MOD-02 Overlay UI
✅ MOD-03 Audio Capture (Rust)
✅ MOD-04 Voice Activity Detection
✅ MOD-05 Parakeet ASR Service
✅ MOD-06 LLM Inference Server
✅ MOD-07 RAG Context Store
✅ MOD-08 Central Orchestrator
✅ MOD-09 WebSocket Layer
✅ MOD-10 Screen Capture & Vision
✅ MOD-11 Prompt Engineering
✅ MOD-12 Global Hotkeys
✅ MOD-13 Integration Testing
✅ MOD-14 Packaging

Update MODULE_STATUS.md to show 15/15 DONE.
Update PROJECT_MANAGEMENT.md with completion date.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
