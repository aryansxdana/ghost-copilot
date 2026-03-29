/**
 * apps/desktop/src/preload/index.ts
 * MOD-01: Preload script — exposes a safe, typed API bridge to the renderer.
 *
 * Security rules:
 *  - contextIsolation: true  → renderer cannot access Node APIs directly
 *  - Only explicitly listed methods are exposed via contextBridge
 *  - All IPC calls go through named channels validated in ipc-handlers.ts
 */

import { contextBridge, ipcRenderer } from 'electron'

// ── Type declaration (also used by renderer via window.ghostAPI) ──
export interface GhostAPI {
  // Window control
  toggleCapture: (enable: boolean) => Promise<{ ok: boolean; mouseCapture: boolean }>
  setOpacity: (opacity: number) => Promise<{ ok: boolean; opacity: number }>
  getPosition: () => Promise<[number, number]>
  hideWindow: () => Promise<void>
  showWindow: () => Promise<void>

  // Hotkey events (MOD-12 will add registration; listeners defined here)
  onHotkey: (channel: HotkeyChannel, callback: () => void) => void
  offHotkey: (channel: HotkeyChannel, callback: () => void) => void

  // Vision (MOD-10)
  startVisionCapture: (payload: { intervalMs: number; region?: CaptureRegion }) => Promise<void>
  stopVisionCapture: () => Promise<void>
  onVisionResult: (callback: (result: VisionResult) => void) => void

  // Setup (MOD-14)
  downloadModels: (modelId: string) => Promise<void>
  onDownloadProgress: (callback: (progress: DownloadProgress) => void) => void

  // App info
  getVersion: () => Promise<string>
  getPlatform: () => Promise<{ platform: string; arch: string }>
}

type HotkeyChannel =
  | 'hotkey:toggle-capture'
  | 'hotkey:toggle-visibility'
  | 'hotkey:clear-hint'
  | 'hotkey:manual-hint'

interface CaptureRegion { x: number; y: number; width: number; height: number }
interface VisionResult {
  extracted_code: string | null
  problem_description: string | null
  language: string | null
  errors_detected: string[]
}
interface DownloadProgress { model: string; output: string; percent?: number }

// ── Expose API to renderer via contextBridge ──────────────────
contextBridge.exposeInMainWorld('ghostAPI', {
  // Window control
  toggleCapture: (enable: boolean) =>
    ipcRenderer.invoke('window:toggle-capture', enable),

  setOpacity: (opacity: number) =>
    ipcRenderer.invoke('window:set-opacity', opacity),

  getPosition: () =>
    ipcRenderer.invoke('window:get-position'),

  hideWindow: () =>
    ipcRenderer.invoke('window:hide'),

  showWindow: () =>
    ipcRenderer.invoke('window:show'),

  // Hotkey event listeners (one-way: main → renderer)
  onHotkey: (channel: HotkeyChannel, callback: () => void) => {
    const validChannels: HotkeyChannel[] = [
      'hotkey:toggle-capture',
      'hotkey:toggle-visibility',
      'hotkey:clear-hint',
      'hotkey:manual-hint',
    ]
    if (validChannels.includes(channel)) {
      ipcRenderer.on(channel, (_event) => callback())
    }
  },

  offHotkey: (channel: HotkeyChannel, callback: () => void) => {
    ipcRenderer.removeListener(channel, (_event) => callback())
  },

  // Vision
  startVisionCapture: (payload: { intervalMs: number; region?: CaptureRegion }) =>
    ipcRenderer.invoke('vision:start-capture', payload),

  stopVisionCapture: () =>
    ipcRenderer.invoke('vision:stop-capture'),

  onVisionResult: (callback: (result: VisionResult) => void) => {
    ipcRenderer.on('vision:result', (_event, result) => callback(result))
  },

  // Setup / download
  downloadModels: (modelId: string) =>
    ipcRenderer.invoke('setup:download-models', modelId),

  onDownloadProgress: (callback: (progress: DownloadProgress) => void) => {
    ipcRenderer.on('setup:download-progress', (_event, progress) => callback(progress))
  },

  // App info
  getVersion: () => ipcRenderer.invoke('app:version'),
  getPlatform: () => ipcRenderer.invoke('app:platform'),
} satisfies GhostAPI)
