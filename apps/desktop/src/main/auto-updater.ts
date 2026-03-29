/**
 * apps/desktop/src/main/auto-updater.ts
 * GAP-02: electron-updater integration.
 * Checks GitHub releases on startup and notifies the renderer when an update is ready.
 *
 * The renderer can call ipcMain 'updater:install-now' to quit-and-install immediately.
 */

import { autoUpdater } from 'electron-updater'
import { ipcMain } from 'electron'
import { getMainWindow } from './window-manager'

export function initAutoUpdater(): void {
  // Only run in production — skip in dev to avoid noise
  if (!process.env.ELECTRON_RENDERER_URL === undefined) return   // dev check
  if (process.env.GHOST_ENV === 'development') return

  autoUpdater.autoDownload = true
  autoUpdater.autoInstallOnAppQuit = true

  // ── Events ────────────────────────────────────────────────
  autoUpdater.on('checking-for-update', () => {
    console.log('[Updater] Checking for update…')
  })

  autoUpdater.on('update-available', (info) => {
    console.log('[Updater] Update available:', info.version)
    getMainWindow()?.webContents.send('updater:update-available', { version: info.version })
  })

  autoUpdater.on('update-not-available', () => {
    console.log('[Updater] App is up to date.')
  })

  autoUpdater.on('download-progress', (progress) => {
    getMainWindow()?.webContents.send('updater:download-progress', {
      percent: Math.round(progress.percent),
      transferred: progress.transferred,
      total: progress.total,
    })
  })

  autoUpdater.on('update-downloaded', (info) => {
    console.log('[Updater] Update downloaded:', info.version)
    getMainWindow()?.webContents.send('updater:update-ready', { version: info.version })
  })

  autoUpdater.on('error', (err) => {
    console.error('[Updater] Error:', err.message)
  })

  // ── IPC: renderer requests immediate install ────────────────
  ipcMain.handle('updater:install-now', () => {
    autoUpdater.quitAndInstall()
  })

  // ── Check on startup (after 5s delay to let app settle) ────
  setTimeout(() => {
    autoUpdater.checkForUpdatesAndNotify().catch((e) => {
      console.warn('[Updater] Check failed (non-fatal):', e.message)
    })
  }, 5_000)
}
