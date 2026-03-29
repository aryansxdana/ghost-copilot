# MOD-00: Project Bootstrap & Monorepo Setup

## Module Identity
- **ID:** MOD-00
- **Status:** NOT_STARTED
- **Dependencies:** None — this is the root module
- **Dependents:** ALL other modules depend on this

## Mission
Set up the complete monorepo directory structure, toolchain, environment files, and shared configuration so every subsequent agent has a clean, consistent workspace to drop their code into.

---

## Context (Self-Contained)

GhostCopilot is a multi-language monorepo:
- **Electron frontend** written in TypeScript/React
- **Rust audio engine** compiled as a native Node module
- **Python orchestrator** using FastAPI
- **Docker services** for ASR and LLM

You must create the skeleton directory tree, initialize all package managers, and set up the shared configuration that binds them together. You do NOT implement any features — you only create scaffolding.

---

## Directory Structure to Create

```
ghost-copilot/
├── apps/
│   └── desktop/               ← Electron app (MOD-01, MOD-02, MOD-12)
│       ├── src/
│       │   ├── main/          ← Electron main process
│       │   ├── renderer/      ← React UI
│       │   └── preload/       ← Electron preload scripts
│       ├── package.json
│       └── tsconfig.json
├── services/
│   ├── orchestrator/          ← FastAPI Python service (MOD-08)
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   └── pyproject.toml
│   ├── asr/                   ← Parakeet ASR (MOD-05)
│   │   └── docker-compose.yml
│   └── llm/                   ← vLLM inference (MOD-06)
│       └── docker-compose.yml
├── crates/
│   └── audio-engine/          ← Rust audio capture (MOD-03, MOD-04)
│       ├── src/
│       │   └── lib.rs
│       └── Cargo.toml
├── config/
│   ├── .env.example
│   └── models.yaml
├── docker/
│   └── docker-compose.full.yml
├── tests/
│   └── .gitkeep
├── scripts/
│   ├── setup.sh
│   └── setup.ps1
├── .gitignore
├── README.md                  ← (already exists)
├── AGENT_PROTOCOL.md          ← (already exists)
├── INTERFACES.md              ← (already exists)
├── MODULE_STATUS.md           ← (already exists)
├── DECISIONS_LOG.md           ← (already exists)
└── PROJECT_MANAGEMENT.md      ← (already exists)
```

---

## Implementation Tasks

- [ ] **T1** — Create all directories in the tree above
- [ ] **T2** — Initialize Electron app: run `npm init` in `apps/desktop/`, install electron, react, react-dom, tailwindcss, typescript, @types/react, @types/node, electron-builder
- [ ] **T3** — Create `apps/desktop/tsconfig.json` with strict TypeScript config targeting ES2022
- [ ] **T4** — Create `apps/desktop/package.json` with scripts: `dev`, `build`, `package`
- [ ] **T5** — Initialize Rust crate: run `cargo init --lib` in `crates/audio-engine/`
- [ ] **T6** — Create `crates/audio-engine/Cargo.toml` with dependencies: `cpal = "0.15"`, `napi = "2"`, `napi-derive = "2"`, `silero-vad` (or `ort` for ONNX runtime)
- [ ] **T7** — Create `services/orchestrator/requirements.txt`:
  ```
  fastapi>=0.111.0
  uvicorn[standard]>=0.29.0
  websockets>=12.0
  numpy>=1.26.0
  torch>=2.3.0
  onnxruntime>=1.18.0
  sqlite-vec>=0.1.0
  sentence-transformers>=3.0.0
  httpx>=0.27.0
  python-dotenv>=1.0.0
  ```
- [ ] **T8** — Create `config/.env.example` with all required environment variables
- [ ] **T9** — Create `docker/docker-compose.full.yml` referencing both ASR and LLM services
- [ ] **T10** — Create `scripts/setup.sh` (macOS/Linux) and `scripts/setup.ps1` (Windows) to automate first-time setup
- [ ] **T11** — Create `.gitignore` covering node_modules, target/, __pycache__, .env, *.gguf, *.bin model files
- [ ] **T12** — Update `MODULE_STATUS.md` marking MOD-00 DONE

---

## File Contents

### `config/.env.example`
```env
# Ports
ORCHESTRATOR_PORT=8000
LLM_PORT=8001
ASR_PORT=9000
VISION_PORT=9001

# Models
LLM_MODEL=Qwen/Qwen3-8B
LLM_QUANTIZATION=fp8
ASR_MODEL=nvidia/parakeet-tdt-0.6b-v3

# Audio
AUDIO_SAMPLE_RATE=16000
AUDIO_CHUNK_MS=50
VAD_SILENCE_THRESHOLD_MS=500
VAD_SPEECH_THRESHOLD=0.5

# RAG
EMBED_MODEL=nomic-embed-text
SQLITE_DB_PATH=./data/ghostcopilot.db
RAG_TOP_K=3

# Platform
PLATFORM=auto  # auto | nvidia | apple_silicon
```

### `config/models.yaml`
```yaml
primary_llm:
  name: Qwen3-8B
  hf_id: Qwen/Qwen3-8B
  quantization: fp8
  context_length: 131072
  vram_required_gb: 8

fallback_llm:
  name: Mistral-Small-3
  hf_id: mistralai/Mistral-Small-3.1-24B-Instruct-2503
  quantization: Q4_K_M
  context_length: 32768
  vram_required_gb: 6

asr_nvidia:
  name: Parakeet-TDT-0.6B-v3
  hf_id: nvidia/parakeet-tdt-0.6b-v3
  rtfx: 3000

asr_apple:
  name: parakeet.cpp
  source: https://github.com/Frikallo/parakeet.cpp
  backend: Metal
```

### `apps/desktop/package.json` (skeleton)
```json
{
  "name": "ghost-copilot",
  "version": "0.1.0",
  "main": "dist/main/index.js",
  "scripts": {
    "dev": "electron-vite dev",
    "build": "electron-vite build",
    "package": "electron-builder"
  },
  "dependencies": {
    "react": "^18.3.0",
    "react-dom": "^18.3.0"
  },
  "devDependencies": {
    "electron": "^31.0.0",
    "electron-vite": "^2.3.0",
    "electron-builder": "^24.0.0",
    "typescript": "^5.4.0",
    "@types/react": "^18.3.0",
    "tailwindcss": "^3.4.0"
  }
}
```

---

## Acceptance Criteria

- [ ] AC1: Running `ls apps/desktop/ services/ crates/ config/ docker/ scripts/` shows all directories exist
- [ ] AC2: `cd apps/desktop && npm install` completes without errors
- [ ] AC3: `cd crates/audio-engine && cargo check` completes without errors
- [ ] AC4: `config/.env.example` contains all 14 environment variables listed above
- [ ] AC5: `MODULE_STATUS.md` shows MOD-00 as DONE

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-00 — Project Bootstrap & Monorepo Setup
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- apps/desktop/ (Electron + React skeleton)
- crates/audio-engine/ (Rust crate skeleton)
- services/orchestrator/ (FastAPI skeleton)
- config/.env.example, config/models.yaml
- docker/docker-compose.full.yml
- scripts/setup.sh, scripts/setup.ps1
- .gitignore

NEXT MODULES UNLOCKED (all can start in parallel):
  MOD-01, MOD-02, MOD-03, MOD-05, MOD-06, MOD-07

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTIONS (send to up to 5 parallel agents):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

AGENT A → MOD-01:
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-01 — Stealth Window (Electron BrowserWindow).
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-01_stealth-window.md
MOD-00 is complete. The monorepo skeleton exists at apps/desktop/.
Complete all tasks, meet acceptance criteria, output the Handoff Prompt.

AGENT B → MOD-03:
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-03 — Audio Capture Engine (Rust/cpal).
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-03_audio-capture.md
MOD-00 is complete. The Rust crate skeleton exists at crates/audio-engine/.
Complete all tasks, meet acceptance criteria, output the Handoff Prompt.

AGENT C → MOD-05:
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-05 — Parakeet ASR Service.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-05_transcription.md
MOD-00 is complete. Docker is available.
Complete all tasks, meet acceptance criteria, output the Handoff Prompt.

AGENT D → MOD-06:
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-06 — LLM Inference Server (vLLM).
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-06_llm-inference.md
MOD-00 is complete.
Complete all tasks, meet acceptance criteria, output the Handoff Prompt.

AGENT E → MOD-07:
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-07 — RAG Context Store (SQLite).
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-07_rag-context.md
MOD-00 is complete. Python environment is set up in services/orchestrator/.
Complete all tasks, meet acceptance criteria, output the Handoff Prompt.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
