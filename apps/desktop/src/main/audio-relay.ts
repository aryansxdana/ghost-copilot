/**
 * apps/desktop/src/main/audio-relay.ts
 * MOD-09: Bridges the Rust audio-engine binary to the orchestrator's
 *         /audio-ingest WebSocket endpoint.
 *
 * Flow:
 *   Rust audio-engine (stdout: raw PCM16 binary)
 *       └─→ Node.js child_process pipe
 *               └─→ ws://localhost:8000/audio-ingest  (binary frames)
 *
 * On connection open, sends an AUDIO_META JSON frame (IC-06).
 * Binary PCM16 frames (800 bytes / 50ms at 16kHz mono) are forwarded as-is.
 *
 * Backpressure: if the WebSocket send buffer is too large, frames are dropped
 * (latency over reliability — an old hint is worthless).
 */

import { spawn, ChildProcess } from 'child_process'
import * as path from 'path'
import * as fs from 'fs'
import WebSocket from 'ws'

const ORCHESTRATOR_AUDIO_URL = 'ws://localhost:8000/audio-ingest'
const AUDIO_ENGINE_BINARY    = path.join(process.resourcesPath ?? '.', 'bin', 'audio-engine')
const RECONNECT_DELAY_MS     = 2000
const MAX_BUFFERED_BYTES      = 64 * 1024  // 64 KB back-pressure threshold

// IC-06 metadata frame
const AUDIO_META = JSON.stringify({
  type: 'AUDIO_META',
  source: 'loopback',   // captures system audio (interview audio from Zoom etc.)
  sample_rate: 16000,
  channels: 1,
})

export interface AudioRelay {
  stop: () => void
  isRunning: () => boolean
}

export function startAudioRelay(): AudioRelay {
  let stopped = false
  let ws: WebSocket | null = null
  let audioBin: ChildProcess | null = null
  let reconnectTimer: NodeJS.Timeout | null = null

  // ── Launch Rust binary ──────────────────────────────────────────────────
  function spawnBinary(): ChildProcess | null {
    if (!fs.existsSync(AUDIO_ENGINE_BINARY)) {
      // In development the binary hasn't been compiled yet — use a stub
      console.warn(
        '[AudioRelay] audio-engine binary not found at',
        AUDIO_ENGINE_BINARY,
        '— audio relay will be inactive until MOD-03 builds the binary.',
      )
      return null
    }

    const proc = spawn(AUDIO_ENGINE_BINARY, ['--mode', 'loopback', '--output', 'stdout'], {
      stdio: ['ignore', 'pipe', 'pipe'],
    })

    proc.stderr?.on('data', (d: Buffer) =>
      console.error('[AudioRelay] audio-engine stderr:', d.toString()),
    )

    proc.on('close', (code) => {
      if (!stopped) {
        console.warn(`[AudioRelay] audio-engine exited (${code}), restarting in ${RECONNECT_DELAY_MS}ms`)
        reconnectTimer = setTimeout(connect, RECONNECT_DELAY_MS)
      }
    })

    return proc
  }

  // ── Connect to orchestrator and pipe binary frames ──────────────────────
  function connect() {
    if (stopped) return

    ws = new WebSocket(ORCHESTRATOR_AUDIO_URL)

    ws.on('open', () => {
      console.log('[AudioRelay] Connected to orchestrator audio-ingest')

      // Send IC-06 metadata frame first
      ws!.send(AUDIO_META)

      // Spawn (or reuse) the Rust binary
      audioBin = spawnBinary()
      if (!audioBin) return

      audioBin.stdout!.on('data', (chunk: Buffer) => {
        if (
          ws?.readyState === WebSocket.OPEN &&
          (ws as WebSocket & { bufferedAmount?: number }).bufferedAmount ?? 0 < MAX_BUFFERED_BYTES
        ) {
          ws.send(chunk)  // Raw PCM16 binary frame
        } else {
          // Back-pressure: drop this frame rather than queue indefinitely
        }
      })
    })

    ws.on('error', (err) => {
      console.error('[AudioRelay] WebSocket error:', err.message)
    })

    ws.on('close', () => {
      if (!stopped) {
        console.warn(`[AudioRelay] Disconnected, retrying in ${RECONNECT_DELAY_MS}ms`)
        audioBin?.kill()
        audioBin = null
        reconnectTimer = setTimeout(connect, RECONNECT_DELAY_MS)
      }
    })
  }

  // ── Start ───────────────────────────────────────────────────────────────
  connect()

  // ── Public handle ───────────────────────────────────────────────────────
  return {
    stop: () => {
      stopped = true
      if (reconnectTimer) clearTimeout(reconnectTimer)
      audioBin?.kill()
      ws?.close()
    },
    isRunning: () => !stopped && ws?.readyState === WebSocket.OPEN,
  }
}
