/**
 * apps/desktop/src/renderer/components/TranscriptPane.tsx
 * MOD-02: Shows the last N transcript entries with speaker labels.
 * Collapsible via a toggle button.
 */

import { useState } from 'react'
import type { TranscriptMessage } from '../types/messages'

interface TranscriptPaneProps {
  entries: TranscriptMessage[]
}

const SPEAKER_META: Record<string, { icon: string; label: string; color: string }> = {
  interviewer: { icon: '👤', label: 'Interviewer', color: 'text-ghost-muted' },
  candidate:   { icon: '🎤', label: 'You',         color: 'text-ghost-text' },
}

export default function TranscriptPane({ entries }: TranscriptPaneProps) {
  const [collapsed, setCollapsed] = useState(false)

  const visible = entries.slice(-3)

  return (
    <div className="bg-ghost-surface/60 rounded-xl border border-white/[0.06] overflow-hidden">
      {/* Header row */}
      <button
        className="
          w-full flex items-center justify-between
          px-3 py-1.5
          text-xs text-ghost-muted
          hover:text-ghost-text transition-colors
          cursor-pointer select-none
        "
        onClick={() => setCollapsed((c) => !c)}
        aria-expanded={!collapsed}
      >
        <span className="font-medium tracking-wide uppercase opacity-60">Transcript</span>
        <span className="opacity-40 text-[10px]">{collapsed ? '▼' : '▲'}</span>
      </button>

      {/* Entries */}
      {!collapsed && (
        <div className="px-3 pb-2 space-y-1">
          {visible.length === 0 ? (
            <p className="text-xs text-ghost-muted opacity-40 m-0">No transcript yet.</p>
          ) : (
            visible.map((entry, idx) => {
              const meta = SPEAKER_META[entry.speaker] ?? SPEAKER_META.interviewer
              return (
                <div key={idx} className="flex gap-1.5 items-start">
                  <span className="text-[11px] shrink-0 mt-[1px]">{meta.icon}</span>
                  <p className={`text-xs leading-snug m-0 opacity-80 ${meta.color} truncate`}>
                    {entry.text}
                  </p>
                </div>
              )
            })
          )}
        </div>
      )}
    </div>
  )
}
