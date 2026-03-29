/**
 * apps/desktop/src/main/window-manager.ts
 * MOD-01: Stealth Window — BrowserWindow creation and compositor manipulation.
 *
 * Stealth mechanism:
 *  Windows  → SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) via setContentProtection()
 *  macOS    → [NSWindow setSharingType: NSWindowSharingNone] via setContentProtection()
 *  Linux    → No native stealth support; warning logged
 */

import { BrowserWindow, screen, app } from 'electron'
import path from 'path'

let _win: BrowserWindow | null = null

// ─────────────────────────────────────────────────────────────
// Public: create the stealth overlay window
// ─────────────────────────────────────────────────────────────
export function createStealthWindow(): BrowserWindow {
  const { width, height } = screen.getPrimaryDisplay().workAreaSize

  const win = new BrowserWindow({
    width: 420,
    height: 680,

    // ── Transparency & framing ───────────────────────────────
    transparent: true,
    backgroundColor: '#00000000',
    frame: false,
    hasShadow: false,
    resizable: false,

    // ── Always-on-top ────────────────────────────────────────
    alwaysOnTop: true,
    skipTaskbar: true,

    // ── macOS-specific compositor hints ──────────────────────
    ...(process.platform === 'darwin' && {
      hiddenInMissionControl: true,
      visibleOnAllWorkspaces: true,
      type: 'panel',           // Excluded from Exposé / Mission Control
    }),

    // ── Security: isolated renderer, no Node in renderer ─────
    webPreferences: {
      preload: path.join(__dirname, '../preload/index.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,           // sandbox:true breaks preload path resolution in dev
      webSecurity: true,
    },
  })

  // ── Stealth: exclude from ALL screen capture pipelines ──────
  win.setContentProtection(true)

  if (process.platform === 'linux') {
    console.warn(
      '[GhostCopilot] setContentProtection has no effect on Linux X11/Wayland. ' +
      'The overlay WILL be visible in screen recordings on this platform.'
    )
  }

  // ── Click-through: pass mouse events to z-layer below ───────
  // { forward: true } still delivers mousemove so hover CSS works
  win.setIgnoreMouseEvents(true, { forward: true })

  // ── Z-order: sit above screen-savers (highest Electron level) ─
  win.setAlwaysOnTop(true, 'screen-saver')

  // ── Position: top-right corner, 20px inset ──────────────────
  positionWindow(win)

  _win = win
  return win
}

// ─────────────────────────────────────────────────────────────
// Public: position window top-right, 20px from each edge
// ─────────────────────────────────────────────────────────────
export function positionWindow(win?: BrowserWindow): void {
  const target = win ?? _win
  if (!target) return

  const { width: sw, height: sh } = screen.getPrimaryDisplay().workAreaSize
  const [ww, wh] = target.getSize()
  const x = sw - ww - 20
  const y = 20
  target.setPosition(x, y)
}

// ─────────────────────────────────────────────────────────────
// Public: toggle mouse capture on / off
//   enable=true  → overlay accepts clicks (interaction mode)
//   enable=false → overlay is click-through (stealth mode, default)
// ─────────────────────────────────────────────────────────────
export function toggleMouseCapture(enable: boolean): void {
  if (!_win) return
  _win.setIgnoreMouseEvents(!enable, { forward: true })
}

// ─────────────────────────────────────────────────────────────
// Public: set window opacity (0.0 fully invisible → 1.0 fully visible)
// ─────────────────────────────────────────────────────────────
export function updateWindowOpacity(opacity: number): void {
  if (!_win) return
  const clamped = Math.max(0.1, Math.min(1.0, opacity))
  _win.setOpacity(clamped)
}

// ─────────────────────────────────────────────────────────────
// Public: getter so other modules (hotkeys, IPC) can reference the window
// ─────────────────────────────────────────────────────────────
export function getMainWindow(): BrowserWindow | null {
  return _win
}

// ─────────────────────────────────────────────────────────────
// Internal: load the renderer URL / file
// ─────────────────────────────────────────────────────────────
export function loadRenderer(win: BrowserWindow): void {
  if (process.env.ELECTRON_RENDERER_URL) {
    // Dev mode: electron-vite HMR server
    win.loadURL(process.env.ELECTRON_RENDERER_URL)
  } else {
    // Production: load built index.html
    win.loadFile(path.join(__dirname, '../renderer/index.html'))
  }
}
