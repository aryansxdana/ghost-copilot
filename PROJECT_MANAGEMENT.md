# 🗓️ Project Management — GhostCopilot

---

## Project Goal

Deliver a fully functional, locally-hosted AI interview copilot with:
- Sub-500ms end-to-end latency
- Absolute stealth (invisible to all major screen-share platforms)
- Zero cloud dependency
- Cross-platform support (Windows + macOS primary, Linux secondary)

---

## Milestones

| # | Milestone | Modules Required | Target |
|---|-----------|-----------------|--------|
| M1 | Stealth overlay renders on screen, invisible to Zoom | MOD-00, MOD-01, MOD-02 | Sprint 1 |
| M2 | Audio pipeline captures both mic and loopback | MOD-03, MOD-04 | Sprint 1 |
| M3 | Parakeet ASR transcribes live audio end-to-end | MOD-05 | Sprint 2 |
| M4 | LLM generates responses from transcript | MOD-06, MOD-07, MOD-11 | Sprint 2 |
| M5 | Full pipeline works: audio → transcript → hint on overlay | MOD-08, MOD-09 | Sprint 3 |
| M6 | Hotkeys and mouse pass-through work | MOD-12 | Sprint 3 |
| M7 | Screen capture + vision model reads code from screen | MOD-10 | Sprint 4 |
| M8 | All latency targets met, system stable for 60-min session | MOD-13 | Sprint 4 |
| M9 | Packaged installer for Windows and macOS | MOD-14 | Sprint 5 |

---

## Sprint Plan

### Sprint 1 — Foundation (Parallel: up to 5 agents)
- MOD-00: Project Bootstrap (must complete first, ~1 day)
- MOD-01: Stealth Window
- MOD-02: Overlay UI
- MOD-03: Audio Capture
- MOD-05: Parakeet Service (Docker setup)
- MOD-06: LLM Inference (vLLM setup)
- MOD-07: RAG Store

### Sprint 2 — Integration (Parallel: up to 3 agents)
- MOD-04: VAD (depends on MOD-03)
- MOD-08: Orchestrator (depends on MOD-05, MOD-06, MOD-07)
- MOD-11: Prompt Engineering (depends on MOD-07)

### Sprint 3 — Communication & UX (Parallel: up to 2 agents)
- MOD-09: WebSocket Layer (depends on MOD-01, MOD-08)
- MOD-12: Hotkeys (depends on MOD-01, MOD-02)

### Sprint 4 — Advanced Features & QA (Sequential)
- MOD-10: Screen Capture & Vision
- MOD-13: Integration Testing (depends on ALL)

### Sprint 5 — Shipping
- MOD-14: Packaging (depends on MOD-13)

---

## Tech Stack Summary

| Layer | Technology | Version |
|-------|-----------|---------|
| Desktop Framework | Electron | 31+ |
| UI | React + Tailwind CSS | 18 + 3.4 |
| Audio Capture | Rust + cpal | cpal 0.15+ |
| VAD | Silero VAD | v5 |
| ASR Model | NVIDIA Parakeet TDT 0.6B v3 | Latest |
| ASR Runtime (NVIDIA) | NeMo Framework (Docker) | 24.x |
| ASR Runtime (Apple) | parakeet.cpp | Latest |
| LLM | Qwen3-8B (primary) / Mistral Small 3 (fallback) | Q4_K_M quant |
| LLM Server | vLLM | 0.5+ |
| Orchestrator | FastAPI + uvicorn | 0.111+ |
| RAG Database | SQLite + sqlite-vec | 3.45+ |
| Embeddings | nomic-embed-text (local, via Ollama) | Latest |
| Vision Model | Qwen-VL or Llama 3.2 Vision | 7B |
| Packaging | electron-builder | Latest |
| Container | Docker + Docker Compose | Latest |

---

## Update Log

| Date | Updated By | Change |
|------|-----------|--------|
| 2026-03-28 | Project Architect | Initial project structure created |
| — | — | — |
