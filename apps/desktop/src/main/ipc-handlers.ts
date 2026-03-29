/**
 * apps/desktop/src/main/ipc-handlers.ts
 * MOD-01: All IPC channels between the renderer process and main process.
 * MOD-10: Updated — vision:start-capture and vision:stop-capture now implemented.
 *
 * Channel naming convention:  '<domain>:<action>'
 * All handlers use ipcMain.handle() (request-response) unless noted.
 */

import { ipcMain, app } from 'electron'
import { spawn } from 'child_process'
import { launchOrchestrator, stopOrchestrator } from './service-launcher'
import {
  toggleMouseCapture,
  updateWindowOpacity,
  getMainWindow,
} from './window-manager'
import { startPeriodicCapture, CaptureRegion } from './screen-capturer'

// Vision capture stop function — kept module-scoped so stop-capture can cancel it
let stopCapture: (() => void) | null = null

const VISION_SERVICE_URL = 'http://localhost:9001/analyze'
const VISION_CAPTURE_INTERVAL_MS = 3000  // IC-05: every 3 seconds

export function registerIpcHandlers(): void {

  // ── Window control channels ────────────────────────────────

  /** Toggle click-through on/off. Called by MOD-12 hotkey logic. */
  ipcMain.handle('window:toggle-capture', (_event, enable: boolean) => {
    toggleMouseCapture(enable)
    return { ok: true, mouseCapture: enable }
  })

  /** Adjust overlay opacity (0.1 – 1.0). */
  ipcMain.handle('window:set-opacity', (_event, opacity: number) => {
    updateWindowOpacity(opacity)
    return { ok: true, opacity }
  })

  /** Return current window position [x, y] in screen coordinates. */
  ipcMain.handle('window:get-position', () => {
    const win = getMainWindow()
    return win ? win.getPosition() : [0, 0]
  })

  /** Hide the overlay completely (win.hide). */
  ipcMain.handle('window:hide', () => {
    const win = getMainWindow()
    win?.hide()
    return { ok: true }
  })

  /** Show the overlay (win.showInactive keeps focus on the interview app). */
  ipcMain.handle('window:show', () => {
    const win = getMainWindow()
    win?.showInactive()
    return { ok: true }
  })

  // ── Vision capture channels (MOD-10) ──────────────────────

  /**
   * Start periodic screen capture.
   * Payload: { intervalMs?: number, region?: CaptureRegion }
   *
   * Captures every intervalMs (default 3 s), POSTs base64 PNG to the vision
   * service at IC-05 (localhost:9001/analyze), and forwards the structured
   * result back to the renderer via 'vision:result'.
   *
   * AC5: if the vision service is down, the loop logs a warning and continues —
   *      no crash, no renderer error, graceful degradation.
   */
  ipcMain.handle('vision:start-capture', (_event, payload: { intervalMs?: number; region?: CaptureRegion }) => {
    // Stop any existing capture loop before starting a new one
    stopCapture?.()

    const intervalMs = payload?.intervalMs ?? VISION_CAPTURE_INTERVAL_MS
    const region     = payload?.region

    stopCapture = startPeriodicCapture(intervalMs, region, async (b64: string) => {
      const mainWindow = getMainWindow()
      if (!mainWindow) return

      try {
        // IC-05: POST to vision service
        const response = await fetch(VISION_SERVICE_URL, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_b64: b64, task: 'extract_code' }),
          signal: AbortSignal.timeout(10_000),  // 10s timeout per IC-05 spec
        })

        if (!response.ok) {
          console.warn(`[Vision] Service returned HTTP ${response.status}`)
          return
        }

        const result = await response.json()
        // Forward to renderer for display / injection into LLM context
        mainWindow.webContents.send('vision:result', result)
      } catch (e) {
        // AC5: graceful degradation — log and continue
        console.warn('[Vision] Vision service unavailable or timed out:', e)
      }
    })

    console.log(`[Vision] Periodic capture started (interval: ${intervalMs}ms)`)
    return { ok: true }
  })

  ipcMain.handle('vision:stop-capture', () => {
    stopCapture?.()
    stopCapture = null
    console.log('[Vision] Periodic capture stopped')
    return { ok: true }
  })

  // ── Setup / first-run channels (MOD-14) ────────────────────────

  /**
   * Pull a model via Ollama.
   * Streams progress lines back to renderer via 'setup:download-progress'.
   * modelId examples: 'qwen3:8b', 'phi4-mini', 'asr:Parakeet TDT 0.6B'
   */
  ipcMain.handle('setup:download-models', async (_event, modelId: string) => {
    const win = getMainWindow()
    if (!win) return { ok: false, reason: 'no_window' }

    // ASR models aren't pulled via Ollama — skip gracefully
    if (modelId.startsWith('asr:')) {
      console.log('[Setup] ASR model handled by Docker/parakeet.cpp — skipping Ollama pull')
      win.webContents.send('setup:download-progress', { model: modelId, output: '100%', percent: 100 })
      return { ok: true }
    }

    return new Promise<{ ok: boolean; reason?: string }>((resolve, reject) => {
      const proc = spawn('ollama', ['pull', modelId], { stdio: ['ignore', 'pipe', 'pipe'] })

      proc.stdout?.on('data', (data: Buffer) => {
        const output = data.toString()
        win.webContents.send('setup:download-progress', { model: modelId, output })
      })

      proc.stderr?.on('data', (data: Buffer) => {
        console.warn('[Setup] ollama stderr:', data.toString())
      })

      proc.on('close', (code) => {
        if (code === 0) {
          resolve({ ok: true })
        } else {
          reject(new Error(`ollama pull ${modelId} failed with exit code ${code}`))
        }
      })

      proc.on('error', (err) => {
        // Ollama not installed — provide helpful message
        const msg = err.message.includes('ENOENT')
          ? 'Ollama is not installed. Visit https://ollama.com to install it.'
          : err.message
        reject(new Error(msg))
      })
    })
  })

  /** Launch the frozen orchestrator binary (called after downloads complete). */
  ipcMain.handle('setup:launch-services', async () => {
    try {
      await launchOrchestrator()
      return { ok: true }
    } catch (e: any) {
      return { ok: false, reason: e?.message ?? 'unknown' }
    }
  })

  /** Stop the orchestrator (called on app quit). */
  ipcMain.handle('setup:stop-services', () => {
    stopOrchestrator()
    return { ok: true }
  })

  // ── App info channels ─────────────────────────────────────

  ipcMain.handle('app:version', () => app.getVersion())

  ipcMain.handle('app:platform', () => ({
    platform: process.platform,
    arch: process.arch,
  }))
}
