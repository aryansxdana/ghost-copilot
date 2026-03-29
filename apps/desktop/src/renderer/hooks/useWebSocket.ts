/**
 * apps/desktop/src/renderer/hooks/useWebSocket.ts
 * MOD-09: Hardened WebSocket hook — full reconnection state machine,
 *         heartbeat ping/pong, sequence numbers, latency measurement.
 *
 * State machine:
 *   IDLE → CONNECTING → CONNECTED → RECONNECTING → CONNECTING → …
 *                                 ↘ FAILED  (after MAX_RETRIES)
 *
 * IC-01 contract: ws://localhost:8000/ws  (text JSON frames)
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import type { IncomingMessage, OutgoingMessage, WsStatus } from '../types/messages'

// ── Config ────────────────────────────────────────────────────────────────────
const WS_URL = 'ws://localhost:8000/ws'
const RECONNECT_DELAYS = [1000, 2000, 4000, 8000, 16000] // ms, exponential
const MAX_RETRIES = RECONNECT_DELAYS.length
const HEARTBEAT_INTERVAL_MS = 15_000

// ── Extended internal state machine ──────────────────────────────────────────
type WSState = 'IDLE' | 'CONNECTING' | 'CONNECTED' | 'RECONNECTING' | 'FAILED'

// Map internal state → the WsStatus enum the UI understands
function toUiStatus(s: WSState): WsStatus {
  switch (s) {
    case 'CONNECTED':                return 'CONNECTED'
    case 'CONNECTING':
    case 'RECONNECTING':             return 'CONNECTING'
    case 'FAILED':                   return 'ERROR'
    default:                         return 'DISCONNECTED'
  }
}

// ── Hook public API ───────────────────────────────────────────────────────────
export interface UseWebSocketReturn {
  /** Coarse status for the UI status bar */
  status: WsStatus
  /** Current reconnect attempt count (0 = first connect) */
  retryCount: number
  /** Last measured PING→PONG round-trip in ms, null until first pong */
  latencyMs: number | null
  /** Send a typed control message upstream (sequence number injected automatically) */
  sendMessage: (msg: OutgoingMessage) => void
  /** Last parsed message from the orchestrator */
  lastMessage: IncomingMessage | null
}

// ── Sequence counter (module-level, resets on page reload) ────────────────────
let globalSeq = 0

export function useWebSocket(): UseWebSocketReturn {
  const [wsState, setWsState] = useState<WSState>('IDLE')
  const [lastMessage, setLastMessage] = useState<IncomingMessage | null>(null)
  const [latencyMs, setLatencyMs] = useState<number | null>(null)
  const [retryCount, setRetryCount] = useState(0)

  // Refs — stable across renders, no need to re-subscribe effects
  const wsRef          = useRef<WebSocket | null>(null)
  const retryRef       = useRef(0)
  const mountedRef     = useRef(true)
  const retryTimerRef  = useRef<ReturnType<typeof setTimeout> | null>(null)
  const heartbeatRef   = useRef<ReturnType<typeof setInterval> | null>(null)
  // Snapshot of last active session — used to auto-restore on reconnect
  const lastSessionRef = useRef<{ resume_id: string; jd_text: string } | null>(null)

  // ── Helpers ──────────────────────────────────────────────────────────────
  const clearHeartbeat = () => {
    if (heartbeatRef.current) {
      clearInterval(heartbeatRef.current)
      heartbeatRef.current = null
    }
  }

  const startHeartbeat = useCallback((ws: WebSocket) => {
    clearHeartbeat()
    heartbeatRef.current = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: 'PING', ts: Date.now(), seq: globalSeq++ }))
      }
    }, HEARTBEAT_INTERVAL_MS)
  }, [])

  // ── Core connect function ─────────────────────────────────────────────────
  const connect = useCallback(() => {
    if (!mountedRef.current) return

    setWsState(retryRef.current === 0 ? 'CONNECTING' : 'RECONNECTING')

    const ws = new WebSocket(WS_URL)
    wsRef.current = ws

    ws.onopen = () => {
      if (!mountedRef.current) { ws.close(); return }

      retryRef.current = 0
      setRetryCount(0)
      setWsState('CONNECTED')
      startHeartbeat(ws)

      // Auto-restore session if we were mid-session before disconnect
      if (lastSessionRef.current) {
        ws.send(JSON.stringify({
          type: 'START_SESSION',
          ...lastSessionRef.current,
          seq: globalSeq++,
        }))
      }
    }

    ws.onmessage = (event: MessageEvent<string>) => {
      if (!mountedRef.current) return
      try {
        const raw = JSON.parse(event.data) as Record<string, unknown>

        // Handle PONG internally — measure latency, don't forward to UI
        if (raw.type === 'PONG' && typeof raw.ts === 'number') {
          setLatencyMs(Date.now() - raw.ts)
          return
        }

        setLastMessage(raw as IncomingMessage)
      } catch {
        // Malformed frame — silently discard
      }
    }

    ws.onerror = () => {
      if (!mountedRef.current) return
      setWsState('RECONNECTING')
    }

    ws.onclose = () => {
      if (!mountedRef.current) return
      clearHeartbeat()

      if (retryRef.current < MAX_RETRIES) {
        const delay = RECONNECT_DELAYS[retryRef.current]
        retryRef.current += 1
        setRetryCount(retryRef.current)
        setWsState('RECONNECTING')
        retryTimerRef.current = setTimeout(connect, delay)
      } else {
        setWsState('FAILED')
      }
    }
  }, [startHeartbeat])

  // ── Mount / unmount ───────────────────────────────────────────────────────
  useEffect(() => {
    mountedRef.current = true
    connect()

    return () => {
      mountedRef.current = false
      clearHeartbeat()
      if (retryTimerRef.current) clearTimeout(retryTimerRef.current)
      wsRef.current?.close()
    }
  }, [connect])

  // ── Public sendMessage (injects sequence number) ──────────────────────────
  const sendMessage = useCallback((msg: OutgoingMessage) => {
    const ws = wsRef.current
    if (ws?.readyState !== WebSocket.OPEN) return

    // Cache session start info for auto-restore on reconnect
    if (msg.type === 'START_SESSION') {
      lastSessionRef.current = { resume_id: msg.resume_id, jd_text: msg.jd_text }
    }
    if (msg.type === 'STOP_SESSION') {
      lastSessionRef.current = null
    }

    ws.send(JSON.stringify({ ...msg, seq: globalSeq++ }))
  }, [])

  return {
    status: toUiStatus(wsState),
    retryCount,
    latencyMs,
    sendMessage,
    lastMessage,
  }
}
