# 👻 GhostCopilot

> Ultra-Low Latency, Stealth AI Interview Copilot — Fully Local, Zero Cloud Dependency

---

## What Is This?

GhostCopilot is a locally-hosted AI interview assistant that:

- 🎙️ Captures **both sides** of the conversation (microphone + system audio loopback)
- ⚡ Transcribes speech in **<35ms** using NVIDIA Parakeet TDT (non-autoregressive)
- 🧠 Generates **real-time hints and answers** via a locally-hosted Small Language Model (Qwen3-8B / Mistral)
- 👻 Renders on an **invisible overlay** that is mathematically excluded from screen-share capture (Zoom, Teams, Meet)
- 🔒 **Zero data leaves your machine** — 100% local, 100% private
- 📄 Uses your **resume + job description** as live RAG context via local SQLite

## End-to-End Latency Target

| Stage | Target |
|---|---|
| Voice Activity Detection | < 1ms per 30ms chunk |
| Audio chunking & dispatch | < 50ms |
| Parakeet Transcription | < 35ms per 10s audio |
| LLM Time-to-First-Token | < 200ms |
| WebSocket delivery to UI | < 10ms |
| **Total End-to-End** | **< 500ms** |

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                  ELECTRON STEALTH OVERLAY                   │
│          (Invisible to screen capture / recording)          │
│              React + Tailwind — ws://localhost:8000          │
└────────────────────────┬────────────────────────────────────┘
                         │ WebSocket (binary audio ↑, text tokens ↓)
┌────────────────────────▼────────────────────────────────────┐
│               CENTRAL ORCHESTRATOR (FastAPI)                │
│                    localhost:8000                            │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────┐  │
│  │  Silero VAD │  │   RAG Store  │  │  Prompt Builder   │  │
│  │  (chunking) │  │  SQLite+vec  │  │  (resume + JD)    │  │
│  └──────┬──────┘  └──────────────┘  └───────────────────┘  │
└─────────┼───────────────────────────────────────────────────┘
          │                               │
          ▼                               ▼
┌─────────────────────┐       ┌───────────────────────┐
│  PARAKEET TDT ASR   │       │  vLLM INFERENCE SERVER │
│   localhost:9000    │       │    localhost:8001       │
│  (Rust C++ / NeMo)  │       │  Qwen3-8B / Mistral    │
└─────────────────────┘       └───────────────────────┘
          ▲
┌─────────────────────┐
│   AUDIO CAPTURE     │
│   Rust/cpal module  │
│  (mic + loopback)   │
└─────────────────────┘
```

## Module Map (15 Modules)

| Module | Name | Layer |
|--------|------|-------|
| MOD-00 | Project Bootstrap & Monorepo Setup | Infrastructure |
| MOD-01 | Stealth Window — Electron BrowserWindow | Frontend |
| MOD-02 | Overlay UI — React/Tailwind Interface | Frontend |
| MOD-03 | Audio Capture Engine (Rust/cpal) | Audio |
| MOD-04 | Voice Activity Detection (Silero VAD) | Audio |
| MOD-05 | Parakeet Transcription Service | ASR |
| MOD-06 | Local LLM Inference Server (vLLM) | Inference |
| MOD-07 | RAG Context Store (SQLite + embeddings) | Context |
| MOD-08 | Central Orchestrator (FastAPI) | Orchestration |
| MOD-09 | WebSocket Communication Layer | Transport |
| MOD-10 | Screen Capture & Vision Integration | Multimodal |
| MOD-11 | System Prompt & Response Formatter | Intelligence |
| MOD-12 | Global Hotkey & Mouse Pass-through | UX |
| MOD-13 | Integration & Latency Testing | QA |
| MOD-14 | Packaging & Distribution | DevOps |

## Quick Start for Agents

1. Read `AGENT_PROTOCOL.md` first — this is mandatory
2. Read `INTERFACES.md` — all API contracts between modules
3. Open your assigned module file in `modules/MOD-XX_*.md`
4. Follow the implementation tasks in order
5. Mark tasks complete in `MODULE_STATUS.md`
6. Run acceptance criteria checks
7. Copy the **Agent Handoff Prompt** at the bottom of your module file and pass it forward

## Project Management Files

| File | Purpose |
|------|---------|
| `AGENT_PROTOCOL.md` | Rules every agent must follow |
| `INTERFACES.md` | All inter-module API contracts |
| `ARCHITECTURE.md` | Deep system architecture reference |
| `MODULE_STATUS.md` | Live status tracker (update this!) |
| `DECISIONS_LOG.md` | Architecture decisions & rationale |
| `PROJECT_MANAGEMENT.md` | Milestones, sprint tracker |

---

*Built from the architectural blueprint in the GhostCopilot Design Document.*
