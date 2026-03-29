# MOD-01: Stealth Window — Electron BrowserWindow

## Module Identity
- **ID:** MOD-01
- **Status:** NOT_STARTED
- **Dependencies:** MOD-00 (monorepo scaffold must exist)
- **Dependents:** MOD-02 (UI runs inside this window), MOD-09 (WebSocket connects from this), MOD-12 (hotkeys attach to this window)

## Mission
Create an Electron BrowserWindow that:
1. Is **completely transparent** and **frameless**
2. **Always floats on top** of all other windows
3. Is **mathematically invisible to screen capture** (Zoom, Teams, Google Meet)
4. Allows **click-through** to the application below by default
5. Is **hidden from the taskbar and Mission Control**

This module creates ONLY the window management code. The UI content rendered inside it is handled by MOD-02.

---

## Context (Self-Contained)

### Why Electron?
Electron uniquely bridges web UI (React) with low-level OS window compositor APIs. No other cross-platform framework exposes `setContentProtection` and `setIgnoreMouseEvents` at the OS level.

### The Stealth Mechanism
On **Windows**: `setContentProtection(true)` triggers the Desktop Window Manager API `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`. This tells the OS compositor to omit this window's framebuffers from any capture pipeline. The window renders to the physical display GPU output but is excluded from virtual capture outputs.

On **macOS**: The same call triggers `[NSWindow setSharingType: NSWindowSharingNone]`. Standard screencasting (CGWindowListCreateImage, ScreenCaptureKit) respects this. **Exception**: Zoom on macOS may use a raw display buffer reader — users must enable "Advanced capture with window filtering" in Zoom settings. Document this for users.

### The Click-Through Mechanism
`win.setIgnoreMouseEvents(true, { forward: true })` passes all mouse events to the z-layer below the overlay. The `{ forward: true }` option ensures mouse move events are still received so hover states can be tracked. When the user presses the global hotkey (handled by MOD-12), the window toggles to `setIgnoreMouseEvents(false)` to accept input.

---

## Files to Create

All files go in `apps/desktop/src/main/`

```
apps/desktop/src/main/
├── window-manager.ts     ← Core window creation and stealth config
├── ipc-handlers.ts       ← IPC channels for renderer ↔ main communication
└── index.ts              ← App entry point (bootstraps window)
```

---

## Implementation Tasks

- [ ] **T1** — Create `apps/desktop/src/main/window-manager.ts`

  This file exports a single `createStealthWindow()` function. The BrowserWindow config:
  ```typescript
  const win = new BrowserWindow({
    width: 420,
    height: 680,
    transparent: true,
    backgroundColor: '#00000000',
    frame: false,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: false,
    hasShadow: false,
    webPreferences: {
      preload: path.join(__dirname, '../preload/index.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
    // macOS specific
    ...(process.platform === 'darwin' && {
      hiddenInMissionControl: true,
      visibleOnAllWorkspaces: true,
    }),
  });
  
  win.setContentProtection(true);
  win.setIgnoreMouseEvents(true, { forward: true });
  win.setAlwaysOnTop(true, 'screen-saver'); // Highest z-level
  ```

- [ ] **T2** — Add `positionWindow()` function that places the window in the top-right corner of the primary display, 20px inset from the edge. Use `screen.getPrimaryDisplay().workAreaSize`.

- [ ] **T3** — Add `toggleMouseCapture(enable: boolean)` function that calls `win.setIgnoreMouseEvents(!enable, { forward: true })`. Export this for MOD-12 to call via IPC.

- [ ] **T4** — Add `updateWindowOpacity(opacity: number)` function (0.0 to 1.0) for the user to adjust visibility.

- [ ] **T5** — Create `apps/desktop/src/main/ipc-handlers.ts` registering these IPC channels:
  ```typescript
  ipcMain.handle('window:toggle-capture', (_, enable: boolean) => toggleMouseCapture(enable))
  ipcMain.handle('window:set-opacity', (_, opacity: number) => updateWindowOpacity(opacity))
  ipcMain.handle('window:get-position', () => win.getPosition())
  ```

- [ ] **T6** — Create `apps/desktop/src/main/index.ts` as the app entry point:
  - On `app.whenReady()`: call `createStealthWindow()`
  - Register `ipc-handlers`
  - On macOS: handle `activate` event to re-create window if all windows closed
  - On all platforms: `app.on('window-all-closed')` quits on non-macOS

- [ ] **T7** — Create `apps/desktop/src/preload/index.ts` exposing a safe bridge:
  ```typescript
  contextBridge.exposeInMainWorld('ghostAPI', {
    toggleCapture: (enable: boolean) => ipcRenderer.invoke('window:toggle-capture', enable),
    setOpacity: (opacity: number) => ipcRenderer.invoke('window:set-opacity', opacity),
  })
  ```

- [ ] **T8** — Add `electron-vite.config.ts` in `apps/desktop/` to configure Vite for Electron with correct `main`, `preload`, and `renderer` entry points.

- [ ] **T9** — Test `setContentProtection` works by running the app and attempting to screen-record with OBS. The window should be invisible in the recording.

- [ ] **T10** — Update `MODULE_STATUS.md` marking MOD-01 DONE.

---

## Platform-Specific Notes

### Windows 10/11
- `WDA_EXCLUDEFROMCAPTURE` requires Windows 10 Build 2004 (version 2004, May 2020) or later.
- If older Windows detected, log a warning but don't crash. The overlay will be visible.

### macOS 12+
- `NSWindowSharingNone` works on macOS 12 Monterey and later.
- Zoom workaround must be documented in the UI (MOD-02 will add a settings note).

### Linux
- `setContentProtection` has **no effect** on most Linux compositors (X11/Wayland).
- Log a warning. The app still functions but is not stealthy on Linux.

---

## Acceptance Criteria

- [ ] AC1: App launches and a transparent frameless window appears in the top-right corner of the screen.
- [ ] AC2: With `setContentProtection(true)` active, opening OBS or any screen recorder shows the overlay window is NOT captured (a black or absent region where the overlay sits).
- [ ] AC3: Clicking through the overlay (when `setIgnoreMouseEvents(true)`) correctly passes clicks to the window behind.
- [ ] AC4: Calling `toggleMouseCapture(true)` via IPC makes the window accept mouse clicks.
- [ ] AC5: Window does not appear in the Windows taskbar or macOS Dock.
- [ ] AC6: On macOS, the window does not appear in Mission Control (F3).

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-01 — Stealth Window (Electron BrowserWindow)
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- apps/desktop/src/main/window-manager.ts
- apps/desktop/src/main/ipc-handlers.ts
- apps/desktop/src/main/index.ts
- apps/desktop/src/preload/index.ts
- apps/desktop/electron-vite.config.ts

SCREEN CAPTURE TEST RESULT: [INVISIBLE / VISIBLE — document result]

NEXT MODULES UNLOCKED: MOD-02, MOD-12 (can now work in parallel)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-02 — Overlay UI (React/Tailwind Interface).

MOD-01 is complete. The Electron stealth window exists and renders content from apps/desktop/src/renderer/.
The window is 420x680px, transparent, top-right of screen.

Before starting:
1. Read: AGENT_PROTOCOL.md
2. Read: INTERFACES.md (IC-01 defines the WebSocket messages you must render)
3. Read: modules/MOD-02_overlay-ui.md

Complete all tasks, meet acceptance criteria, output the Handoff Prompt.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
