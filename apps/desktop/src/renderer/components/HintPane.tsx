/**
 * apps/desktop/src/renderer/components/HintPane.tsx
 * MOD-02: Primary display area — streaming AI response with typewriter cursor.
 *
 * Renders markdown bullet points (lines starting with - or •) as styled list
 * items. Shows a blinking cursor ▌ while streaming is in progress.
 */

import React from 'react'

interface HintPaneProps {
  hint: string
  isStreaming: boolean
}

/** Parse raw hint text into a list of rendered lines */
function parseHint(text: string): React.ReactNode[] {
  if (!text.trim()) return []

  const lines = text.split('\n')
  const nodes: React.ReactNode[] = []

  lines.forEach((line, idx) => {
    const trimmed = line.trimStart()
    const isBullet = trimmed.startsWith('- ') || trimmed.startsWith('• ')
    const content = isBullet ? trimmed.slice(2) : trimmed

    if (!content && !isBullet) {
      // Blank line → small vertical gap
      nodes.push(<div key={idx} className="h-2" />)
      return
    }

    if (isBullet) {
      nodes.push(
        <li
          key={idx}
          className="flex gap-2 items-start text-sm leading-relaxed text-ghost-text"
        >
          <span className="mt-[3px] shrink-0 w-[5px] h-[5px] rounded-full bg-ghost-accent" />
          <span>{content}</span>
        </li>,
      )
    } else {
      nodes.push(
        <p key={idx} className="text-sm leading-relaxed text-ghost-text m-0">
          {content}
        </p>,
      )
    }
  })

  return nodes
}

export default function HintPane({ hint, isStreaming }: HintPaneProps) {
  const isEmpty = !hint.trim()

  return (
    <div
      className="
        flex-1 min-h-0 overflow-y-auto
        bg-black/80 rounded-xl
        px-4 py-3
        border border-white/8
      "
      style={{ backdropFilter: 'blur(12px)' }}
    >
      {isEmpty && !isStreaming ? (
        <p className="text-sm text-ghost-muted opacity-50 m-0">
          Hint will appear here…
        </p>
      ) : (
        <ul className="list-none m-0 p-0 space-y-1">
          {parseHint(hint)}
          {isStreaming && (
            <span
              className="inline-block w-[2px] h-[14px] bg-ghost-accent ml-0.5 align-middle animate-pulse"
              aria-hidden="true"
            />
          )}
        </ul>
      )}
    </div>
  )
}
