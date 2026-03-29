/**
 * apps/desktop/src/main/hotkeys.ts
 * MOD-12: Global hotkey registration via Electron's globalShortcut API.
 *
 * Hotkeys are OS-level and fire regardless of which window has focus —
 * critical for a stealth overlay used during interviews where the code
 * editor or browser always has focus.
 *
 * Platform notes:
 *  - Windows: works out of the box, no extra permissions needed.
 *  - macOS: requires Accessibility permission (System Preferences →
 *    Privacy & Security → Accessibility). A startup check prompts the user.
 *  - Linux: works on X11; may silently fail on some Wayland compositors.
 *    Limitation documented below.
 *
 * Hotkey overrides: set HOTKEY_* env vars in config/.env to override defaults.
 */

import { globalShortcut, app, dialog, systemPreferences } from 'electron'
import { BrowserWindow } from 'electron'

// ── Platform detection ────────────────────────────────────────
const isMac   = process.platform === 'darwin'
const isLinux = process.platform === 'linux'
const MOD     = isMac ? 'Command' : 'Control'

// ── Bindings (overridable via environment variables) ──────────
const BINDINGS = {
  toggleCapture:    process.env.HOTKEY_TOGGLE_CAPTURE    ?? `${MOD}+Shift+G`,
  toggleVisibility: process.env.HOTKEY_TOGGLE_VISIBILITY ?? `${MOD}+Shift+H`,
  clearHint:        process.env.HOTKEY_CLEAR_HINT        ?? `${MOD}+Shift+J`,
  increaseOpacity:  process.env.HOTKEY_INCREASE_OPACITY  ?? `${MOD}+Shift+K`,
  decreaseOpacity:  process.env.HOTKEY_DECREASE_OPACITY  ?? `${MOD}+Shift+L`,
  manualHint:       process.env.HOTKEY_MANUAL_HINT       ?? `${MOD}+Shift+;`,
} as const

// ── Callback interface ────────────────────────────────────────
export interface HotkeyCallbacks {
  onToggleCapture:    () => void
  onToggleVisibility: () => void
  onClearHint:        () => void
  onIncreaseOpacity:  () => void
  onDecreaseOpacity:  () => void
  onManualHint:       () => void
}

// ── macOS Accessibility check ─────────────────────────────────
/**
 * On macOS, globalShortcut silently fails without Accessibility permission.
 * Warns the user on first launch if permission has not been granted.
 */
export function checkAccessibilityPermission(): void {
  if (!isMac) return

  // prompt=false: only reads current trust status, does not show the system dialog
  const trusted = systemPreferences.isTrustedAccessibilityClient(false)
  if (!trusted) {
    console.warn(
      '[Hotkeys] macOS Accessibility permission not granted. ' +
      'Global hotkeys will not work. ' +
      'Grant access in System Preferences → Privacy & Security → Accessibility.'
    )
    dialog.showMessageBoxSync({
      type: 'warning',
      title: 'GhostCopilot — Accessibility Access Required',
      message:
        'GhostCopilot needs Accessibility access to register global hotkeys.\n\n' +
        'Go to: System Preferences → Privacy & Security → Accessibility\n' +
        'Enable GhostCopilot, then restart the app.',
      buttons: ['OK'],
    })
  }
}

// ── Linux Wayland warning ─────────────────────────────────────
function warnLinuxWayland(): void {
  if (!isLinux) return
  console.warn(
    '[Hotkeys] On Linux Wayland compositors, globalShortcut may silently fail. ' +
    'If hotkeys do not respond, try running with XDG_SESSION_TYPE=x11 or ' +
    'use the --ozone-platform=x11 Electron flag.'
  )
}

// ── Registration ──────────────────────────────────────────────
/**
 * Registers all global hotkeys. Call once after the BrowserWindow is created.
 *
 * @param win       The main BrowserWindow — receives IPC events for renderer-side actions.
 * @param callbacks Handler functions executed in the main process for each hotkey.
 */
export function registerHotkeys(win: BrowserWindow, callbacks: HotkeyCallbacks): void {
  checkAccessibilityPermission()
  warnLinuxWayland()

  /**
   * Helper: register one accelerator and log success/failure.
   * AC5: registration failure is logged with a clear warning; app does not crash.
   */
  const register = (
    accelerator: string,
    ipcChannel: string,       // empty string → no renderer notification
    handler: () => void,
  ): void => {
    const ok = globalShortcut.register(accelerator, () => {
      handler()
      if (ipcChannel) {
        win.webContents.send(ipcChannel)
      }
    })
    if (!ok) {
      console.warn(
        `[Hotkeys] FAILED to register "${accelerator}" (${ipcChannel || 'no-ipc'}). ` +
        `It may be claimed by another app. ` +
        `Override with HOTKEY_* env vars in config/.env`
      )
    } else {
      console.log(`[Hotkeys] Registered: ${accelerator}${ipcChannel ? ` → ${ipcChannel}` : ''}`)
    }
  }

  // AC1: toggle mouse capture
  register(BINDINGS.toggleCapture,    'hotkey:toggle-capture',    callbacks.onToggleCapture)
  // AC2: hide/show overlay
  register(BINDINGS.toggleVisibility, 'hotkey:toggle-visibility', callbacks.onToggleVisibility)
  // AC3: clear current hint
  register(BINDINGS.clearHint,        'hotkey:clear-hint',        callbacks.onClearHint)
  // AC4: opacity ±10%, clamped to [0.1, 1.0] — handled entirely in main process
  register(BINDINGS.increaseOpacity,  '',                         callbacks.onIncreaseOpacity)
  register(BINDINGS.decreaseOpacity,  '',                         callbacks.onDecreaseOpacity)
  // Manual re-analysis trigger
  register(BINDINGS.manualHint,       'hotkey:manual-hint',       callbacks.onManualHint)
}

// ── Teardown ──────────────────────────────────────────────────
/**
 * Unregisters all shortcuts. Called on app quit.
 * AC6: prevents OS-level hotkey pollution after the app exits.
 */
export function unregisterHotkeys(): void {
  globalShortcut.unregisterAll()
  console.log('[Hotkeys] All shortcuts unregistered')
}

// Ensure cleanup even if caller forgets
app.on('will-quit', unregisterHotkeys)
