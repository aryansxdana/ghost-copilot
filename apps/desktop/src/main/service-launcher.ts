/**
 * apps/desktop/src/main/service-launcher.ts
 * MOD-14: Launch and manage the bundled orchestrator subprocess.
 *
 * In development:  points to the Python source and runs with `python main.py`
 * In production:   points to the PyInstaller-frozen binary in resources/orchestrator/
 *
 * GAP-03 fix: includes a watchdog that polls /health every 10 s and
 * auto-restarts the orchestrator if it stops responding.
 */

import { spawn, ChildProcess } from 'child_process'
import path from 'path'
import { app } from 'electron'

// ── Constants ────────────────────────────────────────────────
const ORCHESTRATOR_PORT  = process.env.ORCHESTRATOR_PORT  ?? '8000'
const HEALTH_URL         = `http://localhost:${ORCHESTRATOR_PORT}/health`
const POLL_INTERVAL_MS   = 500    // during startup: check every 500ms
const STARTUP_TIMEOUT_MS = 30_000 // give up after 30 s
const WATCHDOG_INTERVAL  = 10_000 // after healthy: re-check every 10 s (GAP-03)
const MAX_RESTARTS       = 3      // don't restart forever

// ── State ────────────────────────────────────────────────────
let _proc:          ChildProcess | null = null
let _watchdogTimer: ReturnType<typeof setInterval> | null = null
let _restartCount   = 0

// ── Internal helpers ─────────────────────────────────────────
function resolveOrchestratorBin(): { cmd: string; args: string[] } {
  if (app.isPackaged) {
    // Production: PyInstaller binary lives in <resourcesPath>/orchestrator/
    const binName = process.platform === 'win32'
      ? 'ghostcopilot-orchestrator.exe'
      : 'ghostcopilot-orchestrator'
    const binPath = path.join(process.resourcesPath, 'orchestrator', binName)
    return { cmd: binPath, args: [] }
  } else {
    // Development: run Python source directly
    const srcPath = path.join(__dirname, '../../../../services/orchestrator/main.py')
    const python  = process.platform === 'win32' ? 'python' : 'python3'
    return { cmd: python, args: [srcPath] }
  }
}

async function isHealthy(): Promise<boolean> {
  try {
    const r = await fetch(HEALTH_URL, { signal: AbortSignal.timeout(3_000) })
    return r.ok
  } catch {
    return false
  }
}

function spawnOrchestrator(): ChildProcess {
  const { cmd, args } = resolveOrchestratorBin()

  console.log(`[Launcher] Starting orchestrator: ${cmd} ${args.join(' ')}`)

  const proc = spawn(cmd, args, {
    env: {
      ...process.env,
      ORCHESTRATOR_PORT,
      GHOST_ENV: app.isPackaged ? 'production' : 'development',
    },
    stdio: ['ignore', 'pipe', 'pipe'],
    detached: false,
  })

  proc.stdout?.on('data', (d: Buffer) =>
    console.log('[Orchestrator]', d.toString().trim()))
  proc.stderr?.on('data', (d: Buffer) =>
    console.warn('[Orchestrator ERR]', d.toString().trim()))

  proc.on('exit', (code, signal) => {
    console.warn(`[Launcher] Orchestrator exited (code=${code}, signal=${signal})`)
    _proc = null
  })

  return proc
}

// ── Public API ────────────────────────────────────────────────

/**
 * Launch the orchestrator and wait until its /health endpoint responds OK.
 * Rejects if the process doesn't become healthy within STARTUP_TIMEOUT_MS.
 */
export async function launchOrchestrator(): Promise<void> {
  if (_proc && !_proc.killed) {
    console.log('[Launcher] Orchestrator already running — skipping launch')
    return
  }

  _proc = spawnOrchestrator()

  // Poll /health until healthy or timeout
  return new Promise<void>((resolve, reject) => {
    const start = Date.now()
    const poll  = setInterval(async () => {
      if (await isHealthy()) {
        clearInterval(poll)
        console.log('[Launcher] Orchestrator is healthy ✅')
        startWatchdog()
        resolve()
      } else if (Date.now() - start > STARTUP_TIMEOUT_MS) {
        clearInterval(poll)
        stopOrchestrator()
        reject(new Error(
          `Orchestrator did not become healthy within ${STARTUP_TIMEOUT_MS / 1000}s. ` +
          'Check that all model services are running.'
        ))
      }
    }, POLL_INTERVAL_MS)
  })
}

/** Kill the orchestrator process cleanly. */
export function stopOrchestrator(): void {
  stopWatchdog()
  if (_proc) {
    console.log('[Launcher] Stopping orchestrator…')
    _proc.kill('SIGTERM')
    _proc = null
  }
}

// ── GAP-03: Service watchdog ──────────────────────────────────

function startWatchdog(): void {
  stopWatchdog()
  _watchdogTimer = setInterval(async () => {
    const healthy = await isHealthy()
    if (!healthy) {
      console.warn('[Watchdog] Orchestrator not responding — attempting restart…')
      if (_restartCount >= MAX_RESTARTS) {
        console.error(`[Watchdog] Max restarts (${MAX_RESTARTS}) reached. Giving up.`)
        stopWatchdog()
        return
      }
      _restartCount++
      stopOrchestrator()
      try {
        await launchOrchestrator()
        console.log(`[Watchdog] Orchestrator restarted successfully (attempt ${_restartCount})`)
      } catch (e) {
        console.error('[Watchdog] Restart failed:', e)
      }
    } else {
      _restartCount = 0  // Reset counter on healthy check
    }
  }, WATCHDOG_INTERVAL)
}

function stopWatchdog(): void {
  if (_watchdogTimer) {
    clearInterval(_watchdogTimer)
    _watchdogTimer = null
  }
}

// ── Ensure clean shutdown on app exit ────────────────────────
app.on('before-quit', stopOrchestrator)
