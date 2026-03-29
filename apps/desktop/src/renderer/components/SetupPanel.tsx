/**
 * apps/desktop/src/renderer/components/SetupPanel.tsx
 * MOD-02: Initial setup form — paste resume + JD then launch session.
 * Hides completely once sessionActive === true (controlled by App).
 */

import { useState } from 'react'

interface SetupPanelProps {
  onStart: (resumeId: string, jdText: string) => void
}

export default function SetupPanel({ onStart }: SetupPanelProps) {
  const [resumeText, setResumeText] = useState('')
  const [jdText, setJdText] = useState('')

  const canStart = resumeText.trim().length > 0 && jdText.trim().length > 0

  const handleStart = () => {
    if (!canStart) return
    // Use a short deterministic ID derived from the first 8 chars of resume
    const resumeId = btoa(resumeText.trim().slice(0, 24)).replace(/[^a-z0-9]/gi, '').slice(0, 8)
    onStart(resumeId, jdText.trim())
  }

  return (
    <div className="flex-1 flex flex-col gap-3 min-h-0 overflow-y-auto">
      <div className="flex flex-col gap-1.5">
        <label className="text-xs font-medium text-ghost-muted uppercase tracking-wide">
          Resume
        </label>
        <textarea
          value={resumeText}
          onChange={(e) => setResumeText(e.target.value)}
          placeholder="Paste your resume text here…"
          rows={6}
          className="
            w-full resize-none rounded-lg
            bg-black/60 border border-white/10
            text-xs text-ghost-text placeholder-ghost-muted/50
            px-3 py-2
            focus:outline-none focus:border-ghost-accent/60
            transition-colors
          "
        />
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-xs font-medium text-ghost-muted uppercase tracking-wide">
          Job Description
        </label>
        <textarea
          value={jdText}
          onChange={(e) => setJdText(e.target.value)}
          placeholder="Paste the job description here…"
          rows={5}
          className="
            w-full resize-none rounded-lg
            bg-black/60 border border-white/10
            text-xs text-ghost-text placeholder-ghost-muted/50
            px-3 py-2
            focus:outline-none focus:border-ghost-accent/60
            transition-colors
          "
        />
      </div>

      <button
        onClick={handleStart}
        disabled={!canStart}
        className="
          w-full py-2.5 rounded-lg
          text-xs font-semibold tracking-wide
          transition-all
          disabled:opacity-30 disabled:cursor-not-allowed
          enabled:bg-ghost-accent enabled:text-white
          enabled:hover:brightness-110 enabled:active:scale-[0.98]
        "
      >
        Start Session
      </button>
    </div>
  )
}
