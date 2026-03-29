# MOD-09: WebSocket Communication Layer

## Module Identity
- **ID:** MOD-09
- **Status:** NOT_STARTED
- **Dependencies:** MOD-01 (Electron window), MOD-02 (React UI), MOD-08 (Orchestrator running)
- **Dependents:** MOD-13 (integration testing validates this layer)

## Mission
Harden and complete the full-duplex WebSocket communication layer between the Electron frontend and the FastAPI orchestrator. This module ensures reliable delivery of binary audio upstream and streamed text tokens downstream, with reconnection logic, heartbeat, and backpressure handling.

---

## Context (Self-Contained)

### What Already Exists
- MOD-02 created `useWebSocket.ts` in the React renderer with basic connection logic
- MOD-08 created `/ws` and `/audio-ingest` endpoints in FastAPI

### What This Module Adds
- **Heartbeat / keepalive** ping-pong (prevents proxy/OS from closing idle connections)
- **Backpressure** on the audio queue (drop oldest if queue full — latency over reliability)
- **Message framing** and sequence numbers for ordering guarantees
- **Binary audio chunking** from the Electron main process to the orchestrator
- **Full reconnection state machine** on both ends

### Transport Architecture
```
Electron Renderer (React)
    │  ws://localhost:8000/ws  (JSON text frames, bidirectional)
    │
Electron Main Process
    │  ws://localhost:8000/audio-ingest  (binary PCM16 + JSON control)
    │  (proxied from Rust audio engine OR captured in Node.js directly)
    │
FastAPI Orchestrator (localhost:8000)
```

---

## Files to Create / Modify

```
apps/desktop/src/
├── main/
│   └── audio-relay.ts      ← NEW: bridges Rust audio engine to orchestrator WS
├── renderer/
│   └── hooks/
│       └── useWebSocket.ts ← ENHANCE: add heartbeat, sequence numbers, reconnect SM
services/orchestrator/
└── ws_manager.py           ← NEW: connection manager for orchestrator side
```

---

## Implementation Tasks

### Frontend: Harden `useWebSocket.ts`

- [ ] **T1** — Enhance `apps/desktop/src/renderer/hooks/useWebSocket.ts` with a full reconnection state machine:
  ```typescript
  type WSState = 'IDLE' | 'CONNECTING' | 'CONNECTED' | 'RECONNECTING' | 'FAILED'
  
  const RECONNECT_DELAYS = [1000, 2000, 4000, 8000, 16000]  // exponential backoff
  ```
  - On `close` or `error`: transition to `RECONNECTING`, wait `RECONNECT_DELAYS[attempt]`, retry
  - After 5 failed attempts: transition to `FAILED`, surface error to UI
  - On successful reconnect: send `START_SESSION` again if session was active

- [ ] **T2** — Add heartbeat logic to `useWebSocket.ts`:
  ```typescript
  // Every 15 seconds, send a ping
  useEffect(() => {
    const interval = setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: 'PING', ts: Date.now() }))
      }
    }, 15000)
    return () => clearInterval(interval)
  }, [])
  ```

- [ ] **T3** — Add sequence numbers to upstream messages:
  ```typescript
  let seq = 0
  function sendMessage(msg: object) {
    ws.send(JSON.stringify({ ...msg, seq: seq++ }))
  }
  ```

- [ ] **T4** — Add latency measurement: on receiving `{ type: 'PONG', ts: number }` from server, compute `Date.now() - ts` and expose as `latencyMs` state.

### Main Process: Audio Relay

- [ ] **T5** — Create `apps/desktop/src/main/audio-relay.ts`:
  - Spawns the Rust `audio-engine` binary as a child process
  - Pipes stdout binary data to the orchestrator WebSocket
  - OR: opens its own audio WebSocket to `ws://localhost:8000/audio-ingest` and relays

  ```typescript
  import { spawn } from 'child_process'
  import WebSocket from 'ws'

  export function startAudioRelay(orchestratorUrl: string) {
    const ws = new WebSocket(`${orchestratorUrl}/audio-ingest`)
    const audioBin = spawn('./bin/audio-engine', ['--url', orchestratorUrl])

    ws.on('open', () => {
      audioBin.stdout.on('data', (chunk: Buffer) => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(chunk)  // Raw binary PCM16
        }
      })
    })

    ws.on('error', (err) => console.error('[AudioRelay] WS error:', err))
    audioBin.on('close', (code) => console.log(`[AudioRelay] audio-engine exited: ${code}`))

    return { stop: () => { audioBin.kill(); ws.close() } }
  }
  ```

- [ ] **T6** — Integrate `startAudioRelay()` into `apps/desktop/src/main/index.ts`: call it after `createStealthWindow()` once the orchestrator is confirmed reachable (HTTP health check to `localhost:8000/health`).

### Orchestrator: Connection Manager

- [ ] **T7** — Create `services/orchestrator/ws_manager.py`:
  ```python
  from fastapi import WebSocket
  from typing import Optional
  import asyncio

  class ConnectionManager:
      """Manages active WebSocket connections with heartbeat support."""
      
      def __init__(self):
          self.connections: dict[str, WebSocket] = {}

      async def connect(self, session_id: str, ws: WebSocket):
          await ws.accept()
          self.connections[session_id] = ws

      def disconnect(self, session_id: str):
          self.connections.pop(session_id, None)

      async def send(self, session_id: str, data: dict) -> bool:
          ws = self.connections.get(session_id)
          if not ws:
              return False
          try:
              await ws.send_json(data)
              return True
          except Exception:
              self.disconnect(session_id)
              return False

      async def broadcast(self, data: dict):
          dead = []
          for sid, ws in self.connections.items():
              try:
                  await ws.send_json(data)
              except Exception:
                  dead.append(sid)
          for sid in dead:
              self.disconnect(sid)

  manager = ConnectionManager()
  ```

- [ ] **T8** — Add PING/PONG handler and `/health` endpoint to `services/orchestrator/main.py`:
  ```python
  @app.get("/health")
  async def health():
      return {"status": "ok", "service": "ghostcopilot-orchestrator"}

  # Inside the /ws handler, handle PING messages:
  if msg["type"] == "PING":
      await websocket.send_json({"type": "PONG", "ts": msg["ts"]})
  ```

- [ ] **T9** — Add backpressure to the audio ingest queue in `pipeline.py`:
  ```python
  # When putting audio into the queue, if full, drop oldest item
  if audio_queue.full():
      try:
          audio_queue.get_nowait()  # Drop oldest
      except asyncio.QueueEmpty:
          pass
  await audio_queue.put((source, chunk))
  ```

- [ ] **T10** — Write `tests/websocket/test_ws.py`:
  - Test 1: Connect, send START_SESSION, verify STATUS response
  - Test 2: Disconnect and reconnect, verify session resumes
  - Test 3: Send 1000 messages rapidly, verify none are dropped (or dropped count is logged)
  - Test 4: Measure round-trip latency of PING→PONG

- [ ] **T11** — Update `MODULE_STATUS.md`.

---

## Acceptance Criteria

- [ ] AC1: WebSocket connection from React UI to orchestrator establishes within 500ms of app launch.
- [ ] AC2: PING→PONG round trip is < 5ms (localhost).
- [ ] AC3: If orchestrator is restarted, the frontend auto-reconnects within 5 seconds.
- [ ] AC4: Sending 500 audio frames in rapid succession doesn't crash the orchestrator (backpressure test).
- [ ] AC5: After reconnect, the UI resumes showing tokens (new session is automatically created).

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-09 — WebSocket Communication Layer
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- apps/desktop/src/main/audio-relay.ts
- apps/desktop/src/renderer/hooks/useWebSocket.ts (enhanced)
- services/orchestrator/ws_manager.py
- tests/websocket/test_ws.py

PING-PONG LATENCY: [Xms]
RECONNECT TEST: [PASS/FAIL]

NEXT MODULES UNLOCKED: MOD-12 (hotkeys), MOD-10 (screen capture)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTIONS (2 parallel agents):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

AGENT A → MOD-12:
Your assignment is MOD-12 — Global Hotkey & Mouse Pass-through.
MOD-01 (stealth window) and MOD-09 (WebSocket layer) are complete.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-12_hotkeys.md

AGENT B → MOD-10:
Your assignment is MOD-10 — Screen Capture & Vision Integration.
MOD-08 (orchestrator) and MOD-06 (LLM inference) are complete.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-10_screen-capture.md
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
