# MOD-12: Global Hotkey & Mouse Pass-through

## Module Identity
- **ID:** MOD-12
- **Status:** NOT_STARTED
- **Dependencies:** MOD-01 (stealth window + IPC), MOD-02 (UI renders toggle state)
- **Dependents:** MOD-13 (integration testing)

## Mission
Implement global hotkey registration so the candidate can instantly toggle the overlay's interactivity and visibility without clicking anything — keeping their hands on the keyboard and eyes on the interview screen at all times.

---

## Context (Self-Contained)

### The UX Problem
The overlay is invisible to screen capture (MOD-01). By default it passes all mouse clicks through to the window below. But the candidate needs to occasionally:
1. **Scroll** through the AI hint
2. **Resize** the overlay region
3. **Dismiss** the current hint
4. **Adjust opacity** without touching the mouse

All of this must be achievable with keyboard shortcuts only, because the candidate cannot visibly reach for a UI button during an interview.

### Key Bindings
| Hotkey | Action |
|--------|--------|
| `Ctrl+Shift+G` (Win/Linux) / `Cmd+Shift+G` (macOS) | Toggle mouse capture on/off |
| `Ctrl+Shift+H` / `Cmd+Shift+H` | Hide/show overlay completely |
| `Ctrl+Shift+J` / `Cmd+Shift+J` | Clear current hint |
| `Ctrl+Shift+K` / `Cmd+Shift+K` | Increase opacity by 10% |
| `Ctrl+Shift+L` / `Cmd+Shift+L` | Decrease opacity by 10% |
| `Ctrl+Shift+;` / `Cmd+Shift+;` | Trigger manual hint (re-analyze last question) |

### Implementation Strategy
Use Electron's `globalShortcut` API — it registers OS-level hotkeys that fire regardless of which window is focused. This is critical: the hotkey must work even when the code editor has focus.

---

## Files to Create / Modify

```
apps/desktop/src/main/
├── hotkeys.ts          ← NEW: global hotkey registration
└── index.ts            ← MODIFY: integrate hotkeys on app ready
apps/desktop/src/renderer/components/
└── ControlBar.tsx      ← MODIFY: show current toggle states
```

---

## Implementation Tasks

- [ ] **T1** — Create `apps/desktop/src/main/hotkeys.ts`:
  ```typescript
  import { globalShortcut, app } from 'electron'
  import { BrowserWindow } from 'electron'

  export interface HotkeyCallbacks {
    onToggleCapture: () => void
    onToggleVisibility: () => void
    onClearHint: () => void
    onIncreaseOpacity: () => void
    onDecreaseOpacity: () => void
    onManualHint: () => void
  }

  const isMac = process.platform === 'darwin'
  const MOD = isMac ? 'Command' : 'Control'

  const BINDINGS = {
    toggleCapture:    `${MOD}+Shift+G`,
    toggleVisibility: `${MOD}+Shift+H`,
    clearHint:        `${MOD}+Shift+J`,
    increaseOpacity:  `${MOD}+Shift+K`,
    decreaseOpacity:  `${MOD}+Shift+L`,
    manualHint:       `${MOD}+Shift+;`,
  }

  export function registerHotkeys(win: BrowserWindow, callbacks: HotkeyCallbacks): void {
    globalShortcut.register(BINDINGS.toggleCapture, () => {
      callbacks.onToggleCapture()
      win.webContents.send('hotkey:toggle-capture')
    })
    globalShortcut.register(BINDINGS.toggleVisibility, () => {
      callbacks.onToggleVisibility()
      win.webContents.send('hotkey:toggle-visibility')
    })
    globalShortcut.register(BINDINGS.clearHint, () => {
      callbacks.onClearHint()
      win.webContents.send('hotkey:clear-hint')
    })
    globalShortcut.register(BINDINGS.increaseOpacity, () => {
      callbacks.onIncreaseOpacity()
    })
    globalShortcut.register(BINDINGS.decreaseOpacity, () => {
      callbacks.onDecreaseOpacity()
    })
    globalShortcut.register(BINDINGS.manualHint, () => {
      callbacks.onManualHint()
      win.webContents.send('hotkey:manual-hint')
    })
  }

  export function unregisterHotkeys(): void {
    globalShortcut.unregisterAll()
  }

  // Ensure hotkeys are released on app quit
  app.on('will-quit', unregisterHotkeys)
  ```

- [ ] **T2** — Modify `apps/desktop/src/main/index.ts` to integrate hotkeys:
  ```typescript
  import { registerHotkeys } from './hotkeys'
  import { toggleMouseCapture, updateWindowOpacity } from './window-manager'

  // After createStealthWindow():
  let isCapturing = false
  let currentOpacity = 0.9
  let isVisible = true

  registerHotkeys(win, {
    onToggleCapture: () => {
      isCapturing = !isCapturing
      toggleMouseCapture(isCapturing)
    },
    onToggleVisibility: () => {
      isVisible = !isVisible
      isVisible ? win.showInactive() : win.hide()
    },
    onClearHint: () => {
      // Signal sent to renderer via IPC (hotkey:clear-hint already sent above)
    },
    onIncreaseOpacity: () => {
      currentOpacity = Math.min(1.0, currentOpacity + 0.1)
      updateWindowOpacity(currentOpacity)
    },
    onDecreaseOpacity: () => {
      currentOpacity = Math.max(0.1, currentOpacity - 0.1)
      updateWindowOpacity(currentOpacity)
    },
    onManualHint: () => {
      // Renderer will handle this via the hotkey:manual-hint IPC event
    },
  })
  ```

- [ ] **T3** — Add IPC listener in `apps/desktop/src/preload/index.ts` to forward hotkey events to renderer:
  ```typescript
  contextBridge.exposeInMainWorld('ghostAPI', {
    // ... existing methods ...
    onHotkey: (channel: string, callback: () => void) => {
      const validChannels = [
        'hotkey:toggle-capture',
        'hotkey:toggle-visibility',
        'hotkey:clear-hint',
        'hotkey:manual-hint'
      ]
      if (validChannels.includes(channel)) {
        ipcRenderer.on(channel, callback)
      }
    },
    offHotkey: (channel: string, callback: () => void) => {
      ipcRenderer.removeListener(channel, callback)
    }
  })
  ```

- [ ] **T4** — Update `apps/desktop/src/renderer/hooks/useSession.ts` to handle hotkey events:
  ```typescript
  useEffect(() => {
    window.ghostAPI.onHotkey('hotkey:clear-hint', () => setCurrentHint(''))
    window.ghostAPI.onHotkey('hotkey:manual-hint', () => {
      // Re-send last question for analysis
      if (lastQuestion) {
        sendMessage({ type: 'RETRIGGER_ANALYSIS', text: lastQuestion })
      }
    })
    return () => {
      window.ghostAPI.offHotkey('hotkey:clear-hint', () => {})
    }
  }, [lastQuestion])
  ```

- [ ] **T5** — Update `apps/desktop/src/renderer/components/ControlBar.tsx` to:
  - Show a "🔴 Mouse: Pass-through" / "🟢 Mouse: Active" indicator
  - Listen to `hotkey:toggle-capture` to update the indicator
  - Show the hotkey cheat sheet on hover (small tooltip)

- [ ] **T6** — Add a hotkey cheat sheet display to the UI — shown on first launch, dismissible with `Esc`:
  ```
  GHOSTCOPILOT SHORTCUTS
  ─────────────────────
  Ctrl+Shift+G  Toggle interaction
  Ctrl+Shift+H  Hide / Show overlay
  Ctrl+Shift+J  Clear hint
  Ctrl+Shift+K  Opacity +10%
  Ctrl+Shift+L  Opacity -10%
  Ctrl+Shift+;  Re-analyze question
  ```

- [ ] **T7** — Handle hotkey conflicts: if a registered shortcut is already taken by the OS or another app, Electron's `globalShortcut.register()` returns `false`. Log a warning and document alternative bindings in `config/.env.example`:
  ```env
  # Hotkey overrides (if defaults conflict)
  HOTKEY_TOGGLE_CAPTURE=Control+Shift+G
  HOTKEY_TOGGLE_VISIBILITY=Control+Shift+H
  ```

- [ ] **T8** — Write `tests/hotkeys/test_hotkeys.md` (manual test plan since hotkeys require OS focus):
  ```
  Test 1: Press Ctrl+Shift+G while a code editor is focused → overlay should accept clicks
  Test 2: Press Ctrl+Shift+H while video call is running → overlay disappears from user view
  Test 3: Press Ctrl+Shift+J → current hint text clears
  Test 4: Press Ctrl+Shift+K x5 → opacity increases to 100%
  Test 5: Open Task Manager (Win) / Activity Monitor (Mac) — verify hotkeys still work
  ```

- [ ] **T9** — Update `MODULE_STATUS.md`.

---

## Platform Considerations

### macOS — Accessibility Permission
`globalShortcut` on macOS requires the app to have **Accessibility** permission (System Preferences → Privacy & Security → Accessibility). Without it, hotkeys silently fail. Add a startup check:
```typescript
import { systemPreferences } = require('electron')
if (process.platform === 'darwin') {
  const trusted = systemPreferences.isTrustedAccessibilityClient(false)
  if (!trusted) {
    // Prompt user to grant permission and restart
    dialog.showMessageBox({ message: 'GhostCopilot needs Accessibility access for global hotkeys.' })
  }
}
```

### Windows
No special permissions needed. Works out of the box.

### Linux
`globalShortcut` may not work on all Wayland compositors. Falls back to X11 mode. Document this limitation.

---

## Acceptance Criteria

- [ ] AC1: Pressing `Ctrl+Shift+G` while a browser is focused toggles the overlay's mouse capture.
- [ ] AC2: Pressing `Ctrl+Shift+H` hides the overlay completely (not just transparent — `win.hide()`).
- [ ] AC3: Pressing `Ctrl+Shift+J` clears the current hint text in the UI.
- [ ] AC4: Opacity hotkeys work in 10% increments, clamped to [0.1, 1.0].
- [ ] AC5: Hotkey registration failure is logged with a clear warning — app does not crash.
- [ ] AC6: All hotkeys are released when the app quits (no OS-level hotkey pollution).

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-12 — Global Hotkey & Mouse Pass-through
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- apps/desktop/src/main/hotkeys.ts
- apps/desktop/src/main/index.ts (modified)
- apps/desktop/src/preload/index.ts (modified)
- tests/hotkeys/test_hotkeys.md

PLATFORM TESTED: [Windows / macOS / Linux]
ACCESSIBILITY PERMISSION CHECK: [Implemented / Not needed on platform]

NEXT MODULES UNLOCKED: MOD-13 (Integration Testing — needs MOD-10, MOD-11, MOD-12)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Check MODULE_STATUS.md.
Once MOD-10, MOD-11, and MOD-12 are all DONE, proceed to MOD-13.

Your assignment is MOD-13 — Integration & Latency Testing.
ALL prior modules (MOD-00 through MOD-12) must be DONE.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-13_testing.md
Complete all tasks, meet acceptance criteria, output the Handoff Prompt.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
