/**
 * apps/desktop/src/renderer/components/StatusBar.tsx
 * MOD-09: Updated to show reconnect attempt count when reconnecting.
 */

import type { WsStatus } from '../types/messages'

interface StatusBarProps {
  status: WsStatus
  latencyMs: number | null
  retryCount?: number
}

const STATUS_CONFIG: Record<WsStatus, { dot: string; label: string }> = {
  CONNECTED:    { dot: 'bg-ghost-success',                   label: 'Live'        },
  CONNECTING:   { dot: 'bg-ghost-warn animate-pulse',        label: 'Connecting…' },
  DISCONNECTED: { dot: 'bg-red-500',                         label: 'Offline'     },
  ERROR:        { dot: 'bg-red-500 animate-pulse',           label: 'Failed'      },
}

export default function StatusBar({ status, latencyMs, retryCount = 0 }: StatusBarProps) {
  const { dot } = STATUS_CONFIG[status]

  const label = status === 'CONNECTING' && retryCount > 0
    ? `Reconnecting (${retryCount}/5)…`
    : STATUS_CONFIG[status].label

  return (
    <div
      className="
        flex items-center justify-between
        px-3 py-0 h-10 shrink-0
        bg-ghost-surface/80 rounded-xl
        border border-white/[0.06]
      "
      style={{ backdropFilter: 'blur(12px)' }}
    >
      {/* Left: dot + brand */}
      <div className="flex items-center gap-2">
        <span className={`w-2 h-2 rounded-full shrink-0 ${dot}`} />
        <span className="text-xs font-semibold text-ghost-text tracking-wide">
          👻 GhostCopilot
        </span>
      </div>

      {/* Right: latency + status label */}
      <div className="flex items-center gap-2">
        {latencyMs !== null && (
          <span className="text-[10px] text-ghost-muted font-mono">
            {latencyMs}ms
          </span>
        )}
        <span className="text-[10px] text-ghost-muted opacity-70">{label}</span>
      </div>
    </div>
  )
}
