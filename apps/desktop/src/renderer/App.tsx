/**
 * apps/desktop/src/renderer/App.tsx
 * MOD-09: Updated — passes retryCount to StatusBar; latencyMs sourced
 *         from useWebSocket (PING/PONG) rather than STATUS messages.
 */

import { useCallback } from 'react'
import ControlBar from './components/ControlBar'
import HintPane from './components/HintPane'
import SetupPanel from './components/SetupPanel'
import StatusBar from './components/StatusBar'
import TranscriptPane from './components/TranscriptPane'
import { useWebSocket } from './hooks/useWebSocket'
import { useSession } from './hooks/useSession'
import type { StartSessionMessage, StopSessionMessage } from './types/messages'

export default function App() {
  const { status, sendMessage, lastMessage, latencyMs, retryCount } = useWebSocket()
  const session = useSession(lastMessage)

  const handleStart = useCallback(
    (resumeId: string, jdText: string) => {
      session.beginSession()
      const msg: StartSessionMessage = {
        type: 'START_SESSION',
        resume_id: resumeId,
        jd_text: jdText,
      }
      sendMessage(msg)
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [sendMessage],
  )

  const handleStop = useCallback(() => {
    session.endSession()
    const msg: StopSessionMessage = { type: 'STOP_SESSION' }
    sendMessage(msg)
  }, [sendMessage]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div
      className="
        w-screen h-screen
        flex flex-col gap-2
        p-2 box-border
        bg-transparent
        select-none
      "
    >
      <StatusBar status={status} latencyMs={latencyMs} retryCount={retryCount} />

      {!session.sessionActive ? (
        <SetupPanel onStart={handleStart} />
      ) : (
        <div className="flex-1 flex flex-col gap-2 min-h-0">
          <TranscriptPane entries={session.transcript} />

          {session.errorMessage && (
            <div className="shrink-0 px-3 py-2 rounded-lg bg-red-900/60 border border-red-500/30">
              <p className="text-xs text-red-300 m-0">{session.errorMessage}</p>
            </div>
          )}

          <HintPane hint={session.currentHint} isStreaming={session.isStreaming} />
        </div>
      )}

      <ControlBar onStop={handleStop} sessionActive={session.sessionActive} />
    </div>
  )
}
