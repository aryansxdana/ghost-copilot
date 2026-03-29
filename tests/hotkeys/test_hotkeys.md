# MOD-12 — Global Hotkey Manual Test Plan

> Global hotkeys require OS-level focus to test — they cannot be exercised
> by automated unit tests. Run these manually with the Electron app in dev mode:
> `cd apps/desktop && npm run dev`
>
> Platform tested: Windows (primary), macOS, Linux (X11)

---

## Pre-Conditions

- GhostCopilot Electron app is running in dev mode.
- A secondary application (code editor / browser) is visible and has keyboard focus.
- On **macOS**: verify GhostCopilot has Accessibility permission in
  System Preferences → Privacy & Security → Accessibility before running tests.
- On **Linux**: ensure `XDG_SESSION_TYPE=x11` (Wayland note: hotkeys may not work).

---

## Test 1 — Toggle Mouse Capture (AC1)

**Shortcut:** `Ctrl+Shift+G` (Win/Linux) or `Cmd+Shift+G` (macOS)

Steps:
1. Click on a code editor so it has focus.
2. Press `Ctrl+Shift+G`.

Expected:
- Overlay status indicator changes from 🔴 "Mouse: Pass-through" → 🟢 "Mouse: Active".
- Clicking on the overlay widget (e.g., opacity slider) now works.
- Console log: `[Hotkeys] Mouse capture: ACTIVE`

3. Press `Ctrl+Shift+G` again.

Expected:
- Indicator reverts to 🔴 "Mouse: Pass-through".
- Clicks pass through to the window below.

**PASS / FAIL:** ___

---

## Test 2 — Hide / Show Overlay (AC2)

**Shortcut:** `Ctrl+Shift+H` / `Cmd+Shift+H`

Steps:
1. Ensure overlay is visible.
2. Press `Ctrl+Shift+H`.

Expected:
- Overlay completely disappears (not just transparent — `win.hide()` behavior).
- GhostCopilot icon is absent from the taskbar (skipTaskbar=true).
- The window below is fully usable, unobstructed.

3. Press `Ctrl+Shift+H` again.

Expected:
- Overlay reappears in its original position via `win.showInactive()` (focus stays on interview app).

**PASS / FAIL:** ___

---

## Test 3 — Clear Current Hint (AC1/AC3)

**Shortcut:** `Ctrl+Shift+J` / `Cmd+Shift+J`

Steps:
1. Start a session and wait for at least one AI hint to appear in HintPane.
2. While a code editor has focus, press `Ctrl+Shift+J`.

Expected:
- HintPane hint text is cleared immediately (empty / placeholder state).
- No crash; session remains active.

**PASS / FAIL:** ___

---

## Test 4 — Opacity Increase (AC4)

**Shortcut:** `Ctrl+Shift+K` / `Cmd+Shift+K`

Steps:
1. Set opacity slider to ~50% manually.
2. Press `Ctrl+Shift+K` five times in quick succession.

Expected:
- After 5 presses, opacity increases by 50 percentage points (to 100% or clamped at 100%).
- Window is more opaque after each press.
- Console logs: `[Hotkeys] Opacity → XX%` for each press.

**PASS / FAIL:** ___

---

## Test 5 — Opacity Decrease (AC4)

**Shortcut:** `Ctrl+Shift+L` / `Cmd+Shift+L`

Steps:
1. Set opacity to 100%.
2. Press `Ctrl+Shift+L` ten times.

Expected:
- Opacity decreases by 10% per press, clamped at minimum 10%.
- After 9 presses from 100%, opacity = 10%.
- 10th press: opacity remains 10% (clamped, not 0%).

**PASS / FAIL:** ___

---

## Test 6 — Re-Analyze Question (Manual Hint)

**Shortcut:** `Ctrl+Shift+;` / `Cmd+Shift+;`

Steps:
1. Ensure a session is active and at least one interviewer transcript line is visible.
2. While browser/editor has focus, press `Ctrl+Shift+;`.

Expected:
- Orchestrator receives a `RETRIGGER_ANALYSIS` message with the last interviewer question text.
- HintPane begins streaming a new AI response.
- Console: no errors.

**PASS / FAIL:** ___

---

## Test 7 — Hotkeys Work Across Applications

Steps:
1. Open Task Manager (Windows) or Activity Monitor (macOS).
2. Bring it to the front so it has focus.
3. Press `Ctrl+Shift+G`.

Expected:
- Overlay indicator changes — hotkey registered at OS level, not application level.

**PASS / FAIL:** ___

---

## Test 8 — Hotkey Registration Failure Does Not Crash (AC5)

Steps:
1. Open another application that registers `Ctrl+Shift+G` (e.g., some IDE plugins do).
2. Launch GhostCopilot.

Expected:
- App starts normally — no crash, no unhandled exception.
- Console shows: `[Hotkeys] FAILED to register "Control+Shift+G" (hotkey:toggle-capture). It may be claimed by another app.`
- Other hotkeys still work.
- Workaround documented: set `HOTKEY_TOGGLE_CAPTURE=Control+Shift+F` in `config/.env`.

**PASS / FAIL:** ___

---

## Test 9 — Hotkeys Released on Quit (AC6)

Steps:
1. Launch GhostCopilot. Confirm `Ctrl+Shift+G` works.
2. Quit GhostCopilot (Cmd+Q / Alt+F4).
3. Open another app that would conflict with the same shortcut (e.g., any app that also uses Ctrl+Shift+G).

Expected:
- No leftover hotkey claim from GhostCopilot.
- Console on quit: `[Hotkeys] All shortcuts unregistered`.

**PASS / FAIL:** ___

---

## Test 10 — macOS Accessibility Permission Dialog (macOS only)

Steps:
1. Remove GhostCopilot from Accessibility list (if previously added).
2. Launch GhostCopilot.

Expected:
- Warning dialog appears: "GhostCopilot needs Accessibility access for global hotkeys."
- After dismissing, app starts normally (hotkeys silently fail but no crash).
- Console: `[Hotkeys] macOS Accessibility permission not granted.`

**PASS / FAIL:** ___

---

## Summary

| Test | Description | Result |
|------|-------------|--------|
| 1    | Toggle mouse capture (focus elsewhere) | ___ |
| 2    | Hide / Show overlay (AC2) | ___ |
| 3    | Clear hint (AC3) | ___ |
| 4    | Opacity +10% x5, clamped at 100% (AC4) | ___ |
| 5    | Opacity -10% x10, clamped at 10% (AC4) | ___ |
| 6    | Re-analyze last question | ___ |
| 7    | Hotkeys work from another application | ___ |
| 8    | Registration failure → log only, no crash (AC5) | ___ |
| 9    | Hotkeys released on quit (AC6) | ___ |
| 10   | macOS Accessibility permission dialog | ___ |
