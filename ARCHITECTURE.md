# 🏗️ Architecture Reference — GhostCopilot

> Deep technical reference. Agents may read this for additional context. It does NOT override INTERFACES.md.

---

## System Overview

GhostCopilot is a **4-runtime, 5-service, fully local AI pipeline** targeting sub-500ms end-to-end latency.

```
┌─────────────────────────────────────────────────────────────────────┐
│                    ELECTRON DESKTOP APP                             │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │         STEALTH OVERLAY (420×680px, transparent)            │   │
│  │         Invisible to Zoom/Teams/Meet via OS compositor       │   │
│  │                                                             │   │
│  │  ┌──────────────┐  ┌─────────────────┐  ┌─────────────┐   │   │
│  │  │  StatusBar   │  │  TranscriptPane  │  │  HintPane   │   │   │
│  │  │  🟢 12ms     │  │  👤 "Can you..." │  │  • Approach │   │   │
│  │  └──────────────┘  └─────────────────┘  │  • Complexity│   │   │
│  │  ┌──────────────────────────────────┐   │  • Edge Cases│   │   │
│  │  │  SetupPanel (hidden after start) │   └─────────────┘   │   │
│  │  └──────────────────────────────────┘                      │   │
│  │  ┌──────────────────────────────────────────────────────┐  │   │
│  │  │  ControlBar: Opacity ●─── [Stop] Ctrl+Shift+G        │  │   │
│  │  └──────────────────────────────────────────────────────┘  │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
│  ELECTRON MAIN PROCESS                                              │
│  ├── window-manager.ts   setContentProtection + setIgnoreMouseEvents│
│  ├── hotkeys.ts          globalShortcut (OS-level, works in bg)     │
│  ├── audio-relay.ts      Rust binary → WS → Orchestrator            │
│  └── service-launcher.ts Spawns Python orchestrator binary          │
└───────────────────┬─────────────────────────────────────────────────┘
                    │ WebSocket (text JSON + binary PCM16)
                    │ ws://localhost:8000
┌───────────────────▼─────────────────────────────────────────────────┐
│                   PYTHON FASTAPI ORCHESTRATOR                        │
│                        localhost:8000                                │
│                                                                      │
│  /ws           ← Frontend WebSocket (tokens downstream)              │
│  /audio-ingest ← Rust audio engine (binary upstream)                 │
│  /debug/inject ← Test injection endpoint                             │
│  /health       ← Service health check                                │
│                                                                      │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────────────────┐    │
│  │  Silero VAD │→ │ Utter.Buffer │→ │    Pipeline (async)      │    │
│  │  < 1ms/30ms │  │ (flush→bytes)│  │  ASR → classify → LLM   │    │
│  └─────────────┘  └──────────────┘  └─────────────────────────┘    │
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │  RAG Store (SQLite + sqlite-vec)                              │   │
│  │  ├── resume chunks (embedded with nomic-embed-text 384d)     │   │
│  │  └── JD chunks → top-3 retrieval in < 50ms                   │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │  Prompt Builder                                               │   │
│  │  classify() → CODING/BEHAVIORAL/SYSTEM_DESIGN/TECH/SMALLTALK │   │
│  │  build_messages() → [system, user] with RAG context injected  │   │
│  └──────────────────────────────────────────────────────────────┘   │
└────────────┬────────────────────────────────┬───────────────────────┘
             │ WebSocket IC-02                 │ HTTP SSE IC-03
             ▼                                ▼
┌────────────────────┐              ┌──────────────────────────────┐
│  PARAKEET TDT ASR  │              │   vLLM INFERENCE SERVER      │
│   localhost:9000   │              │     localhost:8001            │
│                    │              │                               │
│  FastConformer     │              │  Qwen3-8B (fp8, 8GB VRAM)    │
│  TDT decoder       │              │  OR Mistral Small 3 (6GB)    │
│  27ms per 10s      │              │  OR Phi-4-mini (4GB)         │
│                    │              │                               │
│  Path A: NeMo+GPU  │              │  PagedAttention KV-cache      │
│  Path B: C++ Metal │              │  TTFT < 200ms                 │
└────────────────────┘              │  OpenAI-compatible API        │
                                    └──────────────────────────────┘
                                                    │
                                    ┌───────────────▼──────────────┐
                                    │   VISION SERVICE (optional)   │
                                    │     localhost:9001            │
                                    │  Qwen2-VL-7B / LLaVA         │
                                    │  Screen → code extraction     │
                                    └──────────────────────────────┘

┌──────────────────────────────────────────────────────────────────┐
│  RUST AUDIO ENGINE (crates/audio-engine)                          │
│  Runs as subprocess, connects to ws://localhost:8000/audio-ingest │
│                                                                   │
│  Thread 1: cpal MicInput → resample 16kHz → PCM16 → WS           │
│  Thread 2: cpal Loopback → resample 16kHz → PCM16 → WS           │
│  Chunk size: 50ms = 800 bytes per frame                           │
│  Libraries: cpal 0.15, rubato (resampler), tokio-tungstenite      │
└──────────────────────────────────────────────────────────────────┘
```

---

## Stealth Mechanism (Technical)

### Windows (DWM API)
```
Electron setContentProtection(true)
    ↓
SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
    ↓
DWM routes window framebuffer to:
  - Physical display output: ✅ INCLUDED (user sees it)
  - Virtual capture output (OBS, Zoom, Teams): ❌ EXCLUDED
```

### macOS (Quartz Compositor)
```
Electron setContentProtection(true)
    ↓
[NSWindow setSharingType: NSWindowSharingNone]
    ↓
CGWindowListCreateImage: window not included in capture
ScreenCaptureKit: window filtered from capture stream

EXCEPTION: Zoom raw buffer mode → user must enable
           "Advanced capture with window filtering" in Zoom settings
```

---

## Latency Budget Breakdown

```
[Interviewer speaks]
    │
    │ 0ms — Audio frame captured by Rust (50ms chunks)
    │
    ▼
[VAD processes 30ms sub-chunks]
    │ ~1ms per chunk
    │ After 500ms silence: EOT fired
    │
    ▼ ~550ms into silence (50ms buffer dispatch)
[Audio bytes sent to Parakeet ASR via WebSocket]
    │
    │ Parakeet processes entire utterance
    │ ~27ms for typical 10-second utterance
    │
    ▼ ~577ms total
[Orchestrator receives FINAL transcript]
    │
    │ classify(): ~0.1ms
    │ retrieve_relevant() (sqlite-vec): ~30ms
    │ build_messages(): ~1ms
    │
    ▼ ~608ms total
[POST to vLLM with streaming]
    │
    │ vLLM TTFT: ~150-200ms
    │
    ▼ ~760ms total
[First token arrives at orchestrator]
    │
    │ WebSocket send to frontend: ~2ms
    │
    ▼ ~762ms — FIRST BULLET POINT VISIBLE TO CANDIDATE

Note: The 500ms VAD silence buffer is the dominant latency factor.
      Reducing to 300ms would bring total to ~560ms.
      Tradeoff: shorter silence = more false utterance triggers.
```

---

## Data Flow Diagram

```
Interview Audio
    │
    ├── Interviewer voice (system loopback)  ─────┐
    └── Candidate voice (microphone)        ───┐  │
                                              │  │
                                    Rust cpal │  │
                                   (50ms PCM16│  │
                                   WebSocket) │  │
                                              ▼  ▼
                                    Orchestrator /audio-ingest
                                              │
                                         Silero VAD
                                              │ EOT detected
                                              ▼
                                    Parakeet TDT ASR
                                              │
                                         transcript
                                              │
                                       question_detector
                                              │ is question?
                                              ▼
                           ┌──────────────────────────────────┐
                           │ retrieve_relevant (sqlite-vec)    │
                           │ get_system_prompt                 │
                           │ build_messages (classify + format)│
                           └──────────────────┬───────────────┘
                                              │
                                    [optional vision context]
                                    Screen capture → Qwen-VL
                                              │
                                              ▼
                                      vLLM stream
                                              │ tokens
                                              ▼
                                    WebSocket /ws
                                              │
                                    React HintPane
                                    (typewriter effect)
                                              │
                                    Candidate reads hints ✓
```

---

## Security & Privacy Model

| Data | Stays Local? | Notes |
|------|-------------|-------|
| Resume text | ✅ Yes | Stored in SQLite on disk |
| Job description | ✅ Yes | Stored in SQLite on disk |
| Audio recordings | ✅ Yes | Never persisted — processed in-memory |
| Interview transcripts | ✅ Yes | Session memory only, not persisted |
| Screen captures | ✅ Yes | Never persisted — analyzed in-memory |
| AI model weights | ✅ Yes | Downloaded once, stored in ~/.cache |
| Any network calls | ❌ None | Zero external API calls during operation |

---

## Hardware Requirements

| Tier | GPU | RAM | Storage | Model |
|------|-----|-----|---------|-------|
| Optimal | NVIDIA 8GB+ VRAM | 16GB | 20GB | Qwen3-8B fp8 |
| Good | NVIDIA 6GB VRAM | 12GB | 15GB | Mistral Small 3 |
| Minimum | Apple M1/M2/M3 | 8GB unified | 15GB | Qwen3-8B 4-bit (MLX) |
| Fallback | CPU only | 8GB | 10GB | Phi-4-mini Q4 |
