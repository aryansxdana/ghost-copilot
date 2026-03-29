/**
 * apps/desktop/src/main/screen-capturer.ts
 * MOD-10: Periodic screen capture using Electron's desktopCapturer API.
 *
 * Privacy note: all captured images are processed locally at localhost:9001.
 * Nothing is ever sent outside the machine.
 *
 * Platform notes:
 *  - macOS: requires Screen Recording permission (System Preferences →
 *    Privacy & Security → Screen Recording). Without it, desktopCapturer
 *    returns a blank/black image. A blank-frame guard detects this and warns.
 *  - Windows / Linux: no extra permissions needed.
 */

import { desktopCapturer, screen } from 'electron'

// ── Types ─────────────────────────────────────────────────────
export interface CaptureRegion {
  x: number
  y: number
  width: number
  height: number
}

// ── Constants ─────────────────────────────────────────────────
/**
 * A "blank" capture (black or white frame) has very low variance.
 * We detect it by checking whether the PNG data URL is suspiciously short —
 * a solid-black PNG of any size compresses to < 2 KB.
 */
const BLANK_FRAME_BYTE_THRESHOLD = 2048  // bytes in the base64-decoded result

// ── Core capture ──────────────────────────────────────────────
/**
 * Captures the primary display at full resolution and returns base64-encoded PNG.
 * If `region` is provided, crops to that bounding box before encoding.
 *
 * Throws if no screen source is found (e.g., headless environment).
 * Returns null if the captured frame looks blank (macOS permission not granted).
 */
export async function captureScreenRegion(region?: CaptureRegion): Promise<string | null> {
  const primaryDisplay = screen.getPrimaryDisplay()
  const { width, height } = primaryDisplay.size

  const sources = await desktopCapturer.getSources({
    types: ['screen'],
    thumbnailSize: { width, height },
  })

  if (!sources.length) {
    throw new Error('[ScreenCapturer] No screen sources returned by desktopCapturer')
  }

  // Use the first source (primary display)
  let img = sources[0].thumbnail

  if (region) {
    img = img.crop(region)
  }

  const dataUrl = img.toDataURL()   // "data:image/png;base64,..."
  const base64  = dataUrl.split(',')[1]

  // ── Blank-frame guard (macOS missing Screen Recording permission) ──
  if (base64.length < BLANK_FRAME_BYTE_THRESHOLD) {
    console.warn(
      '[ScreenCapturer] Captured frame appears blank. ' +
      'On macOS, ensure Screen Recording permission is granted: ' +
      'System Preferences → Privacy & Security → Screen Recording.'
    )
    return null
  }

  return base64
}

// ── Periodic capture ──────────────────────────────────────────
/**
 * Starts a setInterval loop that captures the screen every `intervalMs`
 * milliseconds and calls `onCapture` with the base64 PNG.
 *
 * Returns a stop function — call it to cancel the loop and release resources.
 * AC4: the interval is cleared on stop; no lingering references cause memory leaks.
 */
export function startPeriodicCapture(
  intervalMs: number,
  region: CaptureRegion | undefined,
  onCapture: (base64Png: string) => void,
): () => void {
  let running = true

  const id = setInterval(async () => {
    if (!running) return
    try {
      const b64 = await captureScreenRegion(region)
      if (b64) {
        onCapture(b64)
      }
    } catch (e) {
      console.warn('[ScreenCapturer] Capture error:', e)
    }
  }, intervalMs)

  return () => {
    running = false
    clearInterval(id)
    console.log('[ScreenCapturer] Periodic capture stopped')
  }
}
