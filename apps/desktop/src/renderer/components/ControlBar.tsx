/**
 * apps/desktop/src/renderer/components/ControlBar.tsx
 * MOD-02: Bottom bar — opacity slider, stop button, hotkey hint.
 * MOD-12: Updated — shows mouse capture state indicator; listens to
 *         hotkey:toggle-capture IPC event; renders hotkey cheat sheet.
 *
 * Calls window.ghostAPI.setOpacity() which is exposed by MOD-01 preload.
 */

import { useCallback, useEffect, useState } from 'react'

interface ControlBarProps {
  onStop: () => void
  sessionActive: boolean
}

declare global {
  interface Window {
    ghostAPI: {
      setOpacity: (opacity: number) => Promise<{ ok: boolean; opacity: number }>
      onHotkey:  (channel: string, callback: () => void) => void
      offHotkey: (channel: string, callback: () => void) => void
      [key: string]: unknown
    }
  }
}

// ── Hotkey cheat sheet data ───────────────────────────────────
const isMac = typeof navigator !== 'undefined' && /mac/i.test(navigator.platform)
const MOD   = isMac ? '⌘' : 'Ctrl'

const SHORTCUTS = [
  { keys: `${MOD}+Shift+G`, label: 'Toggle mouse interaction' },
  { keys: `${MOD}+Shift+H`, label: 'Hide / Show overlay' },
  { keys: `${MOD}+Shift+J`, label: 'Clear current hint' },
  { keys: `${MOD}+Shift+K`, label: 'Opacity +10%' },
  { keys: `${MOD}+Shift+L`, label: 'Opacity -10%' },
  { keys: `${MOD}+Shift+;`, label: 'Re-analyze question' },
]

export default function ControlBar({ onStop, sessionActive }: ControlBarProps) {
  const [opacity,         setOpacity]         = useState(90)  // 90%
  const [isCapturing,     setIsCapturing]     = useState(false)
  const [showCheatSheet,  setShowCheatSheet]  = useState(false)

  // ── Sync capture-state indicator with hotkey IPC event ───
  useEffect(() => {
    if (!window.ghostAPI?.onHotkey) return

    const handleToggleCapture = (): void => {
      setIsCapturing((prev) => !prev)
    }

    window.ghostAPI.onHotkey('hotkey:toggle-capture', handleToggleCapture)
    return () => {
      window.ghostAPI.offHotkey('hotkey:toggle-capture', handleToggleCapture)
    }
  }, [])

  // ── Dismiss cheat sheet with Escape ──────────────────────
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent): void => {
      if (e.key === 'Escape') setShowCheatSheet(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const handleOpacityChange = useCallback(
    async (value: number) => {
      setOpacity(value)
      try {
        await window.ghostAPI.setOpacity(value / 100)
      } catch {
        // Electron API unavailable during browser dev preview — silently ignore
      }
    },
    [],
  )

  return (
    <>
      {/* ── Main control bar ──────────────────────────────── */}
      <div
        className="
          shrink-0 flex items-center justify-between gap-3
          px-3 py-2 h-[52px]
          bg-ghost-surface/60 rounded-xl
          border border-white/[0.06]
        "
        style={{ backdropFilter: 'blur(12px)' }}
      >
        {/* Mouse capture state indicator */}
        <button
          onClick={() => setShowCheatSheet((v) => !v)}
          title="Show hotkey shortcuts"
          className="
            shrink-0 flex items-center gap-1.5
            px-2 py-0.5 rounded-md
            text-[10px] font-mono font-semibold
            border border-white/[0.08]
            bg-white/[0.04] hover:bg-white/[0.08]
            transition-colors cursor-pointer select-none
          "
        >
          <span
            className={`inline-block w-1.5 h-1.5 rounded-full ${
              isCapturing ? 'bg-green-400' : 'bg-red-400'
            }`}
          />
          <span className={isCapturing ? 'text-green-400' : 'text-ghost-muted'}>
            {isCapturing ? 'Mouse: Active' : 'Mouse: Pass-through'}
          </span>
        </button>

        {/* Opacity control */}
        <div className="flex items-center gap-2 flex-1 min-w-0">
          <span className="text-[10px] text-ghost-muted shrink-0">Opacity</span>
          <input
            type="range"
            min={20}
            max={100}
            step={5}
            value={opacity}
            onChange={(e) => handleOpacityChange(Number(e.target.value))}
            className="flex-1 accent-ghost-accent h-1 cursor-pointer"
            aria-label="Window opacity"
          />
          <span className="text-[10px] text-ghost-muted font-mono w-7 text-right shrink-0">
            {opacity}%
          </span>
        </div>

        {/* Stop button */}
        {sessionActive && (
          <button
            onClick={onStop}
            className="
              shrink-0 px-3 py-1 rounded-lg
              text-[11px] font-semibold text-white
              bg-red-600/80 hover:bg-red-500 active:scale-95
              transition-all
            "
          >
            Stop
          </button>
        )}
      </div>

      {/* ── Hotkey cheat sheet overlay ───────────────────── */}
      {showCheatSheet && (
        <div
          className="
            absolute bottom-[60px] left-3 right-3
            p-3 rounded-xl
            bg-ghost-surface/90 border border-white/[0.10]
            text-[10px] font-mono z-50
          "
          style={{ backdropFilter: 'blur(16px)' }}
        >
          <div className="flex items-center justify-between mb-2">
            <span className="text-ghost-accent font-semibold tracking-wider uppercase text-[9px]">
              GhostCopilot Shortcuts
            </span>
            <button
              onClick={() => setShowCheatSheet(false)}
              className="text-ghost-muted hover:text-white transition-colors text-[10px]"
              title="Close (Esc)"
            >
              ✕
            </button>
          </div>
          <div className="border-t border-white/[0.06] mb-2" />
          <ul className="space-y-1.5">
            {SHORTCUTS.map(({ keys, label }) => (
              <li key={keys} className="flex items-center gap-2">
                <kbd
                  className="
                    shrink-0 px-1.5 py-0.5 rounded
                    bg-white/[0.07] border border-white/[0.10]
                    text-ghost-muted text-[9px] font-mono
                  "
                >
                  {keys}
                </kbd>
                <span className="text-ghost-text/70">{label}</span>
              </li>
            ))}
          </ul>
          <div className="border-t border-white/[0.06] mt-2 pt-1.5 text-ghost-muted/50 text-[8px]">
            Press Esc or click × to close
          </div>
        </div>
      )}
    </>
  )
}
