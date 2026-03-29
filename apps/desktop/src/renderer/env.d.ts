/**
 * apps/desktop/src/renderer/env.d.ts
 * Global type augmentation — makes window.ghostAPI typed in all renderer files.
 */

/// <reference types="vite/client" />

interface CaptureRegion { x: number; y: number; width: number; height: number }
interface VisionResult {
  extracted_code: string | null
  problem_description: string | null
  language: string | null
  errors_detected: string[]
}
interface DownloadProgress { model: string; output: string; percent?: number }

type HotkeyChannel =
  | 'hotkey:toggle-capture'
  | 'hotkey:toggle-visibility'
  | 'hotkey:clear-hint'
  | 'hotkey:manual-hint'

interface Window {
  ghostAPI: {
    toggleCapture: (enable: boolean) => Promise<{ ok: boolean; mouseCapture: boolean }>
    setOpacity: (opacity: number) => Promise<{ ok: boolean; opacity: number }>
    getPosition: () => Promise<[number, number]>
    hideWindow: () => Promise<void>
    showWindow: () => Promise<void>

    onHotkey: (channel: HotkeyChannel, callback: () => void) => void
    offHotkey: (channel: HotkeyChannel, callback: () => void) => void

    startVisionCapture: (payload: { intervalMs: number; region?: CaptureRegion }) => Promise<void>
    stopVisionCapture: () => Promise<void>
    onVisionResult: (callback: (result: VisionResult) => void) => void

    downloadModels: (modelId: string) => Promise<void>
    onDownloadProgress: (callback: (progress: DownloadProgress) => void) => void

    getVersion: () => Promise<string>
    getPlatform: () => Promise<{ platform: string; arch: string }>
  }
}
