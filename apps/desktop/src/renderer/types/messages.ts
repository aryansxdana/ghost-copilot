/**
 * apps/desktop/src/renderer/types/messages.ts
 * MOD-02: TypeScript interfaces for all WebSocket messages (IC-01).
 *
 * Source of truth: INTERFACES.md § IC-01
 */

// ─── Downstream: Orchestrator → Frontend ─────────────────────────────────────

export interface TokenMessage {
  type: 'TOKEN'
  text: string
  done: boolean
}

export interface TranscriptMessage {
  type: 'TRANSCRIPT'
  speaker: 'interviewer' | 'candidate'
  text: string
}

export interface StatusMessage {
  type: 'STATUS'
  message: string
  /** Optional latency in ms included in status pings */
  latency_ms?: number
}

export interface ErrorMessage {
  type: 'ERROR'
  code: string
  message: string
}

/** Union of all messages the frontend can receive */
export type IncomingMessage = TokenMessage | TranscriptMessage | StatusMessage | ErrorMessage

// ─── Upstream: Frontend → Orchestrator ───────────────────────────────────────

export interface StartSessionMessage {
  type: 'START_SESSION'
  resume_id: string
  jd_text: string
}

export interface StopSessionMessage {
  type: 'STOP_SESSION'
}

export interface ToggleHotkeyMessage {
  type: 'TOGGLE_HOTKEY'
  active: boolean
}

/** Union of all messages the frontend can send */
export type OutgoingMessage = StartSessionMessage | StopSessionMessage | ToggleHotkeyMessage

// ─── UI state enums ───────────────────────────────────────────────────────────

export type WsStatus = 'CONNECTING' | 'CONNECTED' | 'DISCONNECTED' | 'ERROR'
