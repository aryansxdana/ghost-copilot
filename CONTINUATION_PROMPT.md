# 🔁 CONTINUATION PROMPT — GhostCopilot
> **Use this when a conversation context runs out mid-session.**
> Copy the filled template below and paste it as the FIRST message to a new agent.

---

## How to Use This File

1. **Before your tokens run out**, fill in the `[SNAPSHOT]` section below.
2. Start a new conversation and paste the filled template as your opening message.
3. The new agent picks up exactly where you left off — no re-explanation needed.

---

## ⚡ CONTINUATION TEMPLATE (copy & fill this in)

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🔁 CONTEXT RESUME — GhostCopilot (Stealth AI Interview Copilot)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

PROJECT     : GhostCopilot
LOCATION    : C:\Users\Aryan\Desktop\Projects\New folder\ghost-copilot\
TOTAL MODS  : 15 (MOD-00 to MOD-14) + see GAPS section below

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
[SNAPSHOT] — Fill this in before your session ends
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

MODULE I WAS WORKING ON : MOD-[XX] — [Module Name]
TASK I WAS ON           : T[N] — [Task description]
STATUS AT CUTOFF        : [what was done, what was half-done]

FILES CREATED SO FAR THIS SESSION:
- [file path 1]
- [file path 2]

LAST DECISION MADE:
[describe any choice you made — library version, approach, etc.]

BLOCKER (if any):
[describe blocker or write "None"]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
INSTRUCTION FOR NEW AGENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

You are resuming work on GhostCopilot — an Ultra-Low Latency Stealth AI
Interview Copilot. Context was cut off in a previous session.

STEP 1 — Read these files (IN ORDER, skip none):
  1. AGENT_PROTOCOL.md          ← rules for all agents
  2. INTERFACES.md              ← API contracts (do not break these)
  3. MODULE_STATUS.md           ← current completion state
  4. modules/MOD-[XX]_*.md      ← the module you are resuming

STEP 2 — Verify the snapshot above matches MODULE_STATUS.md.

STEP 3 — Continue from: Task T[N] of MOD-[XX].
  Do NOT redo completed tasks. Pick up exactly at the stated task.

STEP 4 — When MOD-[XX] is complete, output the Agent Handoff Prompt
  from the bottom of that module file.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## 📍 Current Known State (Update after each module completes)

| Module | Name | Status |
|--------|------|--------|
| MOD-00 | Project Bootstrap | NOT_STARTED |
| MOD-01 | Stealth Window | NOT_STARTED |
| MOD-02 | Overlay UI | NOT_STARTED |
| MOD-03 | Audio Capture (Rust) | NOT_STARTED |
| MOD-04 | Voice Activity Detection | NOT_STARTED |
| MOD-05 | Parakeet ASR Service | NOT_STARTED |
| MOD-06 | LLM Inference Server | NOT_STARTED |
| MOD-07 | RAG Context Store | NOT_STARTED |
| MOD-08 | Central Orchestrator | NOT_STARTED |
| MOD-09 | WebSocket Layer | NOT_STARTED |
| MOD-10 | Screen Capture & Vision | NOT_STARTED |
| MOD-11 | Prompt Engineering | NOT_STARTED |
| MOD-12 | Global Hotkey & Mouse | NOT_STARTED |
| MOD-13 | Integration Testing | NOT_STARTED |
| MOD-14 | Packaging & Distribution | NOT_STARTED |
| MOD-15 | Gap Fixes (see below) | NOT_STARTED |

> Keep this table in sync with MODULE_STATUS.md.

---

## 🔍 Known Gaps (Identified — not yet in a module file)

These were found during architecture review. They must be addressed before MOD-14 is considered truly complete.

### GAP-01: Linux Packaging & Audio Loopback
**Where it belongs:** MOD-03 + MOD-14
- MOD-03 covers Windows (WASAPI) and macOS (AudioTap) loopback but Linux (PipeWire/PulseAudio) is underspecified.
- MOD-14 has no Linux build target (AppImage or .deb).
- **Fix:** Add Linux-specific `cpal` loopback code path in MOD-03 T-tasks, and add `linux: { target: ["AppImage"] }` to `electron-builder.config.js` in MOD-14.

### GAP-02: Auto-Update Mechanism
**Where it belongs:** MOD-14
- `electron-updater` integration is completely absent. After distributing the app, users on v0.1.0 have no way to receive v0.2.0.
- **Fix:** Add `electron-updater` to `electron-builder.config.js`, a GitHub release publish config, and an auto-update check on launch in `service-launcher.ts`.

### GAP-03: Service Health Monitor & Auto-Restart
**Where it belongs:** MOD-08 (Orchestrator)
- If vLLM or the Parakeet container crash mid-interview, only vision has graceful degradation (MOD-10 AC5). The LLM and ASR paths have no restart logic.
- **Fix:** Add a `service-watchdog.ts` in Electron main that polls `/health` on ports 8000, 8001, 9000, 9001 every 10 seconds and spawns a restart if down.

### GAP-04: BYOK (Bring Your Own Key) Support
**Where it belongs:** MOD-07 (RAG/Config)
- The comparison table in the architecture document calls out BYOK as a differentiator. The local LLM path makes it optional, but there is no UI or config path to plug in an OpenAI/Anthropic key as a cloud fallback when no GPU is available.
- **Fix:** Add an optional `OPENAI_API_KEY` env var in `config/.env.example`. The orchestrator should check: if a key is present AND local model is unavailable, route LLM calls to cloud.

### GAP-05: Production Debug Endpoint Removal
**Where it belongs:** MOD-13 → MOD-14
- MOD-13 adds `/debug/inject` WebSocket to the orchestrator for testing. This endpoint must be disabled in production builds.
- **Fix:** Gate it behind `if os.getenv("GHOST_ENV") == "development":` in `services/orchestrator/main.py`. MOD-14 build script must set `GHOST_ENV=production`.

### GAP-06: Electron Security Hardening
**Where it belongs:** MOD-01 (Stealth Window)
- Electron defaults are insecure (`nodeIntegration` can leak, no CSP). The module mentions `contextBridge` but doesn't enforce Content Security Policy or disable `webSecurity` properly.
- **Fix:** Add CSP headers in `BrowserWindow`'s `webPreferences`. Ensure `nodeIntegration: false` and `contextIsolation: true` are explicitly set and tested.

---

## 🗓 Suggested MOD-15 (Gap Fixes Module)

If the above gaps need a dedicated module, use this ID.  
File path: `modules/MOD-15_gap-fixes.md`

Assigned tasks from gaps: GAP-01 through GAP-06 above.  
Dependencies: MOD-01, MOD-03, MOD-07, MOD-08, MOD-13, MOD-14  
Must run before: Final release tagging

---

## 🧠 Quick Architecture Reminder (For New Agents)

```
Ports at a glance:
  ws://localhost:8000/ws       ← Orchestrator ↔ Frontend WebSocket
  http://localhost:8000        ← Orchestrator HTTP (health, session, debug)
  ws://localhost:9000/v1/realtime ← Parakeet ASR WebSocket
  http://localhost:8001/v1     ← vLLM OpenAI-compatible API (LLM)
  http://localhost:9001        ← Vision service (FastAPI)
  ws://localhost:7000          ← Audio engine → Orchestrator

Stack:
  Frontend : Electron + React + Tailwind (TypeScript)
  Audio    : Rust (cpal) compiled to NAPI module
  ASR      : Parakeet-TDT 0.6B via NeMo Docker (NVIDIA) or parakeet.cpp (Apple)
  LLM      : Qwen3-8B via vLLM, port 8001
  Orchestrator : Python FastAPI, port 8000
  RAG      : SQLite + sqlite-vec, file at data/context.db
```

---

*This file is maintained by agents. Update the snapshot table after each module completes.*
