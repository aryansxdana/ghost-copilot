/**
 * apps/desktop/src/renderer/hooks/useSession.ts
 * MOD-02: Session state derived from incoming WebSocket messages.
 * MOD-12: Updated — handles hotkey:clear-hint and hotkey:manual-hint IPC events.
 *
 * Processes TOKEN, TRANSCRIPT, STATUS, ERROR from the orchestrator
 * and exposes clean state + control actions to App.tsx.
 *
 * Control actions (beginSession / endSession) only mutate local state;
 * App.tsx is responsible for firing the WebSocket messages.
 */

import { useCallback, useEffect, useReducer, useRef } from 'react'
import type { IncomingMessage, TranscriptMessage } from '../types/messages'

const MAX_TRANSCRIPT_ENTRIES = 5

// ─── State ────────────────────────────────────────────────────────────────────

interface SessionState {
  sessionActive: boolean
  transcript: TranscriptMessage[]
  currentHint: string
  isStreaming: boolean
  statusMessage: string
  latencyMs: number | null
  errorMessage: string | null
  /** Last question seen in transcript — used for hotkey:manual-hint re-analysis */
  lastQuestion: string | null
}

const INITIAL: SessionState = {
  sessionActive: false,
  transcript: [],
  currentHint: '',
  isStreaming: false,
  statusMessage: 'Waiting for orchestrator…',
  latencyMs: null,
  errorMessage: null,
  lastQuestion: null,
}

// ─── Actions ──────────────────────────────────────────────────────────────────

type Action =
  | { type: 'WS_MESSAGE'; msg: IncomingMessage }
  | { type: 'BEGIN_SESSION' }
  | { type: 'END_SESSION' }
  | { type: 'CLEAR_HINT' }

// ─── Reducer ──────────────────────────────────────────────────────────────────

function reducer(state: SessionState, action: Action): SessionState {
  switch (action.type) {
    case 'BEGIN_SESSION':
      return { ...INITIAL, sessionActive: true, statusMessage: 'Session started' }

    case 'END_SESSION':
      return { ...state, sessionActive: false, isStreaming: false }

    case 'CLEAR_HINT':
      return { ...state, currentHint: '', isStreaming: false }

    case 'WS_MESSAGE': {
      const msg = action.msg
      switch (msg.type) {
        case 'TOKEN':
          if (!msg.done) {
            return { ...state, isStreaming: true, currentHint: state.currentHint + msg.text }
          }
          return { ...state, isStreaming: false }

        case 'TRANSCRIPT': {
          const next = [...state.transcript, msg].slice(-MAX_TRANSCRIPT_ENTRIES)
          // Track the most recent interviewer question for re-analysis
          const lastQuestion =
            msg.speaker === 'interviewer' ? msg.text : state.lastQuestion
          return {
            ...state,
            transcript: next,
            currentHint: '',
            isStreaming: false,
            lastQuestion,
          }
        }

        case 'STATUS':
          return {
            ...state,
            statusMessage: msg.message,
            latencyMs: msg.latency_ms ?? state.latencyMs,
          }

        case 'ERROR':
          return {
            ...state,
            errorMessage: `[${msg.code}] ${msg.message}`,
            isStreaming: false,
          }

        default:
          return state
      }
    }

    default:
      return state
  }
}

// ─── Hook ─────────────────────────────────────────────────────────────────────

export interface UseSessionReturn extends SessionState {
  beginSession: () => void
  endSession:   () => void
  /** Callback for App.tsx to call when it wants to re-trigger analysis */
  triggerManualHint: (() => void) | null
}

export function useSession(
  lastMessage: IncomingMessage | null,
  /** Optional callback that App.tsx provides to send a RETRIGGER_ANALYSIS message */
  onManualHint?: (lastQuestion: string) => void,
): UseSessionReturn {
  const [state, dispatch] = useReducer(reducer, INITIAL)

  // Keep a ref so the hotkey handler always sees the latest lastQuestion
  // without needing to re-register the listener on every state change.
  const lastQuestionRef = useRef<string | null>(null)
  lastQuestionRef.current = state.lastQuestion

  // ── Process incoming WS messages ─────────────────────────
  useEffect(() => {
    if (lastMessage) {
      dispatch({ type: 'WS_MESSAGE', msg: lastMessage })
    }
  }, [lastMessage])

  // ── Hotkey listeners (MOD-12) ─────────────────────────────
  const handleClearHint = useCallback(() => {
    dispatch({ type: 'CLEAR_HINT' })
  }, [])

  const handleManualHint = useCallback(() => {
    const q = lastQuestionRef.current
    if (q && onManualHint) {
      onManualHint(q)
    }
  }, [onManualHint])

  useEffect(() => {
    try {
      window.ghostAPI?.onHotkey('hotkey:clear-hint', handleClearHint)
      window.ghostAPI?.onHotkey('hotkey:manual-hint', handleManualHint)
    } catch {
      // Not running inside Electron — ignore
    }
    return () => {
      try {
        window.ghostAPI?.offHotkey('hotkey:clear-hint', handleClearHint)
        window.ghostAPI?.offHotkey('hotkey:manual-hint', handleManualHint)
      } catch {
        // ignore
      }
    }
  }, [handleClearHint, handleManualHint])

  return {
    ...state,
    beginSession: () => dispatch({ type: 'BEGIN_SESSION' }),
    endSession:   () => dispatch({ type: 'END_SESSION' }),
    triggerManualHint: state.lastQuestion ? handleManualHint : null,
  }
}
