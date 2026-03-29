/**
 * apps/desktop/src/main/index.ts
 * MOD-09: Updated — integrates audio relay after confirming orchestrator
 *         is reachable via HTTP health check.
 * MOD-12: Updated — registers global hotkeys after window creation.
 *
 * Boot sequence:
 *  1. app.whenReady() → createStealthWindow() → loadRenderer()
 *  2. registerIpcHandlers()
 *  3. registerHotkeys()          ← MOD-12
 *  4. waitForOrchestrator() → startAudioRelay()
 *  5. launchOrchestrator()       ← populated by MOD-14
 */

import { app, BrowserWindow } from 'electron'
import { createStealthWindow, loadRenderer, toggleMouseCapture, updateWindowOpacity } from './window-manager'
import { registerIpcHandlers } from './ipc-handlers'
import { startAudioRelay, AudioRelay } from './audio-relay'
import { registerHotkeys } from './hotkeys'
import { launchOrchestrator, stopOrchestrator } from './service-launcher'
import { initAutoUpdater } from './auto-updater'

const ORCHESTRATOR_HEALTH_URL = 'http://localhost:8000/health'
const HEALTH_POLL_INTERVAL_MS = 1000
const HEALTH_MAX_ATTEMPTS     = 30  // 30s total before giving up

// ── Security: restrict navigation to known origins ────────────
app.on('web-contents-created', (_event, contents) => {
  contents.on('will-navigate', (event, url) => {
    const allowed = ['http://localhost:', 'file://']
    if (!allowed.some((prefix) => url.startsWith(prefix))) {
      event.preventDefault()
      console.warn(`[Security] Blocked navigation to: ${url}`)
    }
  })
})

// ── Orchestrator health probe ─────────────────────────────────
async function waitForOrchestrator(): Promise<boolean> {
  for (let i = 0; i < HEALTH_MAX_ATTEMPTS; i++) {
    try {
      const res = await fetch(ORCHESTRATOR_HEALTH_URL)
      if (res.ok) {
        console.log('[Main] Orchestrator is up')
        return true
      }
    } catch {
      // Not yet available — keep polling
    }
    await new Promise((r) => setTimeout(r, HEALTH_POLL_INTERVAL_MS))
  }
  console.error('[Main] Orchestrator did not respond within timeout')
  return false
}

// ── Bootstrap ────────────────────────────────────────────────
let audioRelay: AudioRelay | null = null

app.whenReady().then(async () => {
  // 1. Create the stealth overlay window
  const win = createStealthWindow()

  // 2. Register all IPC channels
  registerIpcHandlers()

  // 3. Load the renderer (dev HMR or production build)
  loadRenderer(win)

  // 4. Register global hotkeys (MOD-12)
  let isCapturing  = false
  let isVisible    = true
  let currentOpacity = 0.9

  registerHotkeys(win, {
    onToggleCapture: () => {
      isCapturing = !isCapturing
      toggleMouseCapture(isCapturing)
      console.log(`[Hotkeys] Mouse capture: ${isCapturing ? 'ACTIVE' : 'PASS-THROUGH'}`)
    },

    onToggleVisibility: () => {
      isVisible = !isVisible
      if (isVisible) {
        win.showInactive()      // showInactive: don't steal focus from interview app
        console.log('[Hotkeys] Overlay shown')
      } else {
        win.hide()              // full hide — not just transparent
        console.log('[Hotkeys] Overlay hidden')
      }
    },

    onClearHint: () => {
      // Renderer receives 'hotkey:clear-hint' via IPC; main process has nothing else to do
    },

    onIncreaseOpacity: () => {
      currentOpacity = Math.min(1.0, Math.round((currentOpacity + 0.1) * 10) / 10)
      updateWindowOpacity(currentOpacity)
      console.log(`[Hotkeys] Opacity → ${Math.round(currentOpacity * 100)}%`)
    },

    onDecreaseOpacity: () => {
      currentOpacity = Math.max(0.1, Math.round((currentOpacity - 0.1) * 10) / 10)
      updateWindowOpacity(currentOpacity)
      console.log(`[Hotkeys] Opacity → ${Math.round(currentOpacity * 100)}%`)
    },

    onManualHint: () => {
      // Renderer receives 'hotkey:manual-hint' via IPC; main process has nothing else to do
    },
  })

  // 5. Launch orchestrator binary (production) or wait for manual start (dev) — MOD-14
  launchOrchestrator().catch((e) =>
    console.warn('[App] Orchestrator launch failed (non-fatal in dev):', e.message)
  )

  // 6. Check for updates — GAP-02
  initAutoUpdater()

  // 7. Start audio relay once orchestrator is ready (non-blocking)
  waitForOrchestrator().then((ok) => {
    if (ok) {
      audioRelay = startAudioRelay()
      console.log('[Main] Audio relay started')
    } else {
      console.warn('[Main] Audio relay skipped — orchestrator unreachable')
    }
  })

  // 8. macOS: re-create window if dock icon clicked with no windows open
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      const newWin = createStealthWindow()
      loadRenderer(newWin)
    }
  })
})

// ── Quit on all windows closed (non-macOS) ───────────────────
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit()
  }
})

// ── Clean shutdown ────────────────────────────────────────────
app.on('before-quit', () => {
  audioRelay?.stop()
  stopOrchestrator()  // MOD-14: kill frozen orchestrator binary on quit (also registered in service-launcher.ts)
  // MOD-12: globalShortcut.unregisterAll() registered via app.on('will-quit') in hotkeys.ts
})
