# MOD-02: Overlay UI — React/Tailwind Interface

## Module Identity
- **ID:** MOD-02
- **Status:** NOT_STARTED
- **Dependencies:** MOD-01 (window must exist), MOD-00 (React/Tailwind installed)
- **Dependents:** MOD-09 (WebSocket connects here), MOD-12 (hotkey state displayed here)

## Mission
Build the React UI that renders inside the stealth Electron window. The UI receives streaming tokens via WebSocket (IC-01) and renders them as a clean, readable overlay. It must be usable while the candidate maintains eye contact with the camera.

---

## Context (Self-Contained)

### Design Constraints
- Window is **420×680px**, transparent background
- Text must be **readable at a glance** — candidate reads hints in <2 seconds
- UI must have **zero visual chrome** — no title bars, shadows, hard borders
- Must support **dark/light mode** (dark mode default for contrast on any background)
- Response text renders as **streaming typewriter** effect as tokens arrive

### WebSocket Message Types (from INTERFACES.md IC-01)
The UI connects to `ws://localhost:8000/ws` and handles:
```typescript
{ type: "TOKEN", text: string, done: boolean }     // Stream response tokens
{ type: "TRANSCRIPT", speaker: string, text: string } // Show transcript
{ type: "STATUS", message: string }                 // Loading / connecting states
{ type: "ERROR", code: string, message: string }    // Error display
```
The UI also sends control messages:
```typescript
{ type: "START_SESSION", resume_id: string, jd_text: string }
{ type: "STOP_SESSION" }
```

### Component Structure
```
App
├── StatusBar          ← connection status, latency indicator
├── TranscriptPane     ← last 2-3 sentences of transcript (collapsible)
├── HintPane           ← main area: streaming AI response as bullet points
├── SetupPanel         ← initial resume + JD upload (hidden after session starts)
└── ControlBar         ← hotkey hints, opacity slider, start/stop
```

---

## Files to Create

```
apps/desktop/src/renderer/
├── App.tsx
├── main.tsx              ← React entry point
├── index.html
├── hooks/
│   ├── useWebSocket.ts   ← WebSocket connection + message handling
│   └── useSession.ts     ← Session state management
├── components/
│   ├── StatusBar.tsx
│   ├── TranscriptPane.tsx
│   ├── HintPane.tsx
│   ├── SetupPanel.tsx
│   └── ControlBar.tsx
├── styles/
│   └── globals.css       ← Tailwind imports
└── types/
    └── messages.ts       ← TypeScript types for all WS messages
```

---

## Implementation Tasks

- [ ] **T1** — Create `apps/desktop/src/renderer/types/messages.ts` with TypeScript interfaces for all WebSocket message types defined in IC-01.

- [ ] **T2** — Create `apps/desktop/src/renderer/hooks/useWebSocket.ts`:
  - Connects to `ws://localhost:8000/ws` on mount
  - Auto-reconnects with exponential backoff (max 5 retries, 1s/2s/4s/8s/16s)
  - Exposes: `{ status, sendMessage, lastMessage }`
  - Status enum: `CONNECTING | CONNECTED | DISCONNECTED | ERROR`

- [ ] **T3** — Create `apps/desktop/src/renderer/hooks/useSession.ts`:
  - Manages: `{ sessionActive, transcript, currentHint, isStreaming }`
  - Processes incoming WebSocket messages and updates state
  - Accumulates TOKEN messages into `currentHint` string
  - Resets `currentHint` when `done: true` is received
  - Stores last 5 transcript entries

- [ ] **T4** — Create `apps/desktop/src/renderer/components/HintPane.tsx`:
  - Renders `currentHint` with a typewriter cursor while `isStreaming`
  - Parses markdown bullet points (lines starting with `-` or `•`) as styled list items
  - Font: `font-mono` or `font-sans`, size `text-sm`, high contrast
  - Background: `bg-black/80` (semi-transparent black), rounded corners
  - Max height with internal scroll if content overflows

- [ ] **T5** — Create `apps/desktop/src/renderer/components/TranscriptPane.tsx`:
  - Shows last 3 transcript entries with speaker label (🎤 You / 👤 Interviewer)
  - Collapsible with a toggle button
  - Smaller text, lower opacity than HintPane

- [ ] **T6** — Create `apps/desktop/src/renderer/components/StatusBar.tsx`:
  - Green dot = CONNECTED, yellow = CONNECTING, red = DISCONNECTED
  - Shows "GhostCopilot" branding text
  - Shows latency in ms when available (received from STATUS messages)

- [ ] **T7** — Create `apps/desktop/src/renderer/components/SetupPanel.tsx`:
  - Textarea for pasting resume text
  - Textarea for pasting job description
  - "Start Session" button that sends `START_SESSION` WS message
  - Hidden once session is active (`sessionActive === true`)

- [ ] **T8** — Create `apps/desktop/src/renderer/components/ControlBar.tsx`:
  - Opacity slider (calls `window.ghostAPI.setOpacity()`)
  - "Stop" button that sends `STOP_SESSION`
  - Hotkey hint text: "Press [Ctrl+Shift+G] to toggle interaction"

- [ ] **T9** — Create `apps/desktop/src/renderer/App.tsx` composing all components. Layout: StatusBar at top, SetupPanel (if not active) or TranscriptPane + HintPane (if active), ControlBar at bottom.

- [ ] **T10** — Configure Tailwind: create `tailwind.config.js` and add to `globals.css`.

- [ ] **T11** — Ensure the root `<html>` and `<body>` have `background: transparent` so the Electron transparent window shows through correctly.

- [ ] **T12** — Update `MODULE_STATUS.md`.

---

## UI Design Spec

```
┌─────────────────────────────────┐  ← 420px wide
│ 🟢 GhostCopilot    12ms  [≡]  │  ← StatusBar (40px)
├─────────────────────────────────┤
│ 👤 "Can you walk me through..." │  ← TranscriptPane (collapsible, ~80px)
│ 🎤 "I implemented a..."         │
├─────────────────────────────────┤
│                                 │
│  • Start with the brute force   │  ← HintPane (main area, ~480px)
│    O(n²) solution, explain it   │
│                                 │
│  • Then optimize: use a HashMap │
│    to achieve O(n) time         │
│                                 │
│  • Mention edge cases: empty    │
│    array, all duplicates        │    ← Streaming cursor ▌
│                                 │
├─────────────────────────────────┤
│  Opacity: ●────────  [Stop]    │  ← ControlBar (60px)
└─────────────────────────────────┘
```

---

## Acceptance Criteria

- [ ] AC1: UI renders inside the Electron window with transparent background (no white/grey box visible).
- [ ] AC2: When the orchestrator is offline, the UI shows DISCONNECTED status and auto-reconnects when the service comes back up.
- [ ] AC3: Streaming tokens from a mock WebSocket server render with a typewriter effect — text appears word by word, not all at once.
- [ ] AC4: Bullet point markdown (`- text`) renders as styled list items, not raw dashes.
- [ ] AC5: Setup panel disappears after START_SESSION is sent; transcript + hint panes appear.
- [ ] AC6: Opacity slider correctly changes window opacity via `window.ghostAPI.setOpacity()`.

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-02 — Overlay UI (React/Tailwind)
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- apps/desktop/src/renderer/ (full React app)
- All 5 components: StatusBar, TranscriptPane, HintPane, SetupPanel, ControlBar
- Hooks: useWebSocket, useSession
- Tailwind configured

NEXT MODULES UNLOCKED: MOD-09 (WebSocket layer), MOD-12 (hotkeys)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-09 — WebSocket Communication Layer.

MOD-01 (stealth window) and MOD-02 (React UI) are complete.
The UI at apps/desktop/src/renderer/ connects to ws://localhost:8000/ws.
The orchestrator WebSocket endpoint must be implemented on the server side.

Before starting:
1. Read: AGENT_PROTOCOL.md
2. Read: INTERFACES.md (IC-01 is your primary contract)
3. Read: modules/MOD-09_websocket-layer.md

Complete all tasks, meet acceptance criteria, output the Handoff Prompt.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
