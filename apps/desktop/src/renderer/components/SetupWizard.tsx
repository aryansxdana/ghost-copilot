/**
 * apps/desktop/src/renderer/components/SetupWizard.tsx
 * MOD-14: First-run setup wizard — shown once when no models are present.
 *
 * Steps:
 *  1 → Welcome
 *  2 → Hardware detection & model recommendation
 *  3 → Model download (progress bars)
 *  4 → Service start (health checks)
 *  5 → Ready — hotkey cheat sheet
 */

import React, { useEffect, useState, useCallback } from 'react'

// ── Types ────────────────────────────────────────────────────
interface HardwareInfo {
  platform: string
  arch: string
  vramGb?: number
  recommendedModel: ModelTier
}

type ModelTier = 'qwen3-8b' | 'mistral-7b' | 'phi4-mini'
type ServiceStatus = 'idle' | 'starting' | 'ok' | 'error'

interface DownloadState {
  llm: number      // 0-100
  asr: number      // 0-100
  llmDone: boolean
  asrDone: boolean
  error?: string
}

interface ServiceState {
  orchestrator: ServiceStatus
  llm: ServiceStatus
  asr: ServiceStatus
}

const MODEL_LABELS: Record<ModelTier, string> = {
  'qwen3-8b':    'Qwen3-8B  (Recommended — best coding accuracy)',
  'mistral-7b':  'Mistral-7B (Mid-tier — fast responses, 6GB VRAM)',
  'phi4-mini':   'Phi-4-mini (Low-spec — 4GB RAM, lightweight)',
}

const MODEL_SIZES: Record<ModelTier, string> = {
  'qwen3-8b':   '~8.1 GB',
  'mistral-7b': '~4.4 GB',
  'phi4-mini':  '~2.3 GB',
}

const HOTKEYS = [
  ['Ctrl+Shift+G', 'Toggle mouse interaction on/off'],
  ['Ctrl+Shift+H', 'Hide / show overlay'],
  ['Ctrl+Shift+J', 'Clear current hint'],
  ['Ctrl+Shift+K', 'Increase opacity +10%'],
  ['Ctrl+Shift+L', 'Decrease opacity −10%'],
  ['Ctrl+Shift+;', 'Re-analyze last question'],
]

// ── Component ────────────────────────────────────────────────
interface Props {
  onComplete: () => void
}

export default function SetupWizard({ onComplete }: Props) {
  const [step, setStep] = useState(1)
  const [hw, setHw] = useState<HardwareInfo | null>(null)
  const [selectedModel, setSelectedModel] = useState<ModelTier>('qwen3-8b')
  const [download, setDownload] = useState<DownloadState>({
    llm: 0, asr: 0, llmDone: false, asrDone: false,
  })
  const [services, setServices] = useState<ServiceState>({
    orchestrator: 'idle', llm: 'idle', asr: 'idle',
  })

  // ── Step 2: detect hardware ──────────────────────────────
  useEffect(() => {
    if (step !== 2) return
    ;(async () => {
      const info = await window.ghostAPI.getPlatform()
      const tier: ModelTier =
        info.arch === 'arm64' ? 'qwen3-8b'   // Apple Silicon unified memory
        : 'qwen3-8b'                          // NVIDIA default — fall back after real VRAM check
      setHw({ ...info, recommendedModel: tier })
      setSelectedModel(tier)
    })()
  }, [step])

  // ── Step 3: model download ───────────────────────────────
  useEffect(() => {
    if (step !== 3) return

    window.ghostAPI.onDownloadProgress((progress) => {
      const pct = parseProgress(progress.output)
      if (progress.model.includes('asr') || progress.model.includes('parakeet')) {
        setDownload(d => ({ ...d, asr: pct, asrDone: pct >= 100 }))
      } else {
        setDownload(d => ({ ...d, llm: pct, llmDone: pct >= 100 }))
      }
    })

    // Kick off both downloads in parallel
    Promise.all([
      window.ghostAPI.downloadModels(selectedModel),
      window.ghostAPI.downloadModels('nvidia/parakeet-tdt-0.6b-v3'),
    ]).then(() => {
      setDownload(d => ({ ...d, llmDone: true, asrDone: true, llm: 100, asr: 100 }))
      setTimeout(() => setStep(4), 800)
    }).catch(err => {
      setDownload(d => ({ ...d, error: String(err) }))
    })
  }, [step, selectedModel])

  // ── Step 4: wait for services to be healthy ──────────────
  useEffect(() => {
    if (step !== 4) return

    const poll = async () => {
      const check = async (url: string): Promise<boolean> => {
        try {
          const r = await fetch(url)
          return r.ok
        } catch { return false }
      }

      setServices(s => ({ ...s, orchestrator: 'starting', llm: 'starting', asr: 'starting' }))

      const interval = setInterval(async () => {
        const [orch, llm, asr] = await Promise.all([
          check('http://localhost:8000/health'),
          check('http://localhost:8001/health'),
          check('http://localhost:9000/health'),
        ])
        setServices({
          orchestrator: orch ? 'ok' : 'starting',
          llm:          llm  ? 'ok' : 'starting',
          asr:          asr  ? 'ok' : 'starting',
        })
        if (orch && llm && asr) {
          clearInterval(interval)
          setTimeout(() => setStep(5), 600)
        }
      }, 1500)

      return () => clearInterval(interval)
    }

    poll()
  }, [step])

  // ── Helpers ──────────────────────────────────────────────
  const parseProgress = (output: string): number => {
    // Ollama outputs lines like "pulling manifest ▕████████▏ 100%"
    const match = output.match(/(\d+)%/)
    return match ? Math.min(100, parseInt(match[1])) : 0
  }

  const statusIcon = (s: ServiceStatus) =>
    s === 'ok'       ? '✅'
    : s === 'starting' ? '⏳'
    : s === 'error'    ? '❌'
    : '○'

  // ── Shared layout wrapper ────────────────────────────────
  const Card: React.FC<{ children: React.ReactNode }> = ({ children }) => (
    <div style={styles.card}>{children}</div>
  )

  // ── Step renderers ────────────────────────────────────────
  const renderStep1 = () => (
    <Card>
      <div style={styles.ghostIcon}>👻</div>
      <h1 style={styles.title}>Welcome to GhostCopilot</h1>
      <p style={styles.body}>
        GhostCopilot runs entirely on your machine — your data never leaves your device.
      </p>
      <p style={styles.body}>
        To get started, we need to download the AI models (~5–10 GB one-time setup).
        This takes 5–15 minutes depending on your internet speed.
      </p>
      <div style={styles.infoBox}>
        <span style={styles.infoIcon}>🔒</span>
        <span>All AI processing happens locally. Zero cloud calls.</span>
      </div>
      <button style={styles.primaryBtn} onClick={() => setStep(2)}>
        Get Started →
      </button>
    </Card>
  )

  const renderStep2 = () => (
    <Card>
      <h1 style={styles.title}>Hardware Detection</h1>
      {hw ? (
        <>
          <div style={styles.hwGrid}>
            <HwRow label="Platform" value={hw.platform} />
            <HwRow label="Architecture" value={hw.arch} />
          </div>
          <p style={styles.sectionLabel}>Select your LLM model:</p>
          {(['qwen3-8b', 'mistral-7b', 'phi4-mini'] as ModelTier[]).map(m => (
            <label key={m} style={styles.radioRow}>
              <input
                type="radio"
                checked={selectedModel === m}
                onChange={() => setSelectedModel(m)}
                style={{ marginRight: 10 }}
              />
              <span>
                <strong>{MODEL_LABELS[m]}</strong>
                <span style={styles.muted}> — {MODEL_SIZES[m]}</span>
                {m === hw.recommendedModel && (
                  <span style={styles.badge}>Recommended</span>
                )}
              </span>
            </label>
          ))}
          <p style={styles.muted}>
            ASR model (Parakeet TDT 0.6B): ~1.2 GB — always downloaded.
          </p>
          <button style={styles.primaryBtn} onClick={() => setStep(3)}>
            Download Models →
          </button>
        </>
      ) : (
        <p style={styles.muted}>Detecting hardware…</p>
      )}
    </Card>
  )

  const renderStep3 = () => (
    <Card>
      <h1 style={styles.title}>Downloading Models</h1>
      <p style={styles.muted}>Do not close the app. This is a one-time setup.</p>

      <ProgressBar
        label={`LLM: ${MODEL_LABELS[selectedModel].split(' ')[0]}  (${MODEL_SIZES[selectedModel]})`}
        pct={download.llm}
        done={download.llmDone}
      />
      <ProgressBar
        label="ASR: Parakeet TDT 0.6B  (~1.2 GB)"
        pct={download.asr}
        done={download.asrDone}
      />

      {download.error && (
        <div style={{ ...styles.infoBox, background: '#3f1515', borderColor: '#dc2626' }}>
          <span style={styles.infoIcon}>❌</span>
          <span>Download failed: {download.error}<br />
            Make sure Ollama is running: <code>ollama serve</code>
          </span>
        </div>
      )}
    </Card>
  )

  const renderStep4 = () => (
    <Card>
      <h1 style={styles.title}>Starting Services</h1>
      <p style={styles.muted}>Launching local AI services…</p>
      <div style={styles.serviceList}>
        {(['orchestrator', 'llm', 'asr'] as const).map(svc => (
          <div key={svc} style={styles.serviceRow}>
            <span style={{ fontSize: 20 }}>{statusIcon(services[svc])}</span>
            <span style={styles.serviceName}>
              {svc === 'orchestrator' ? 'Orchestrator  :8000'
                : svc === 'llm' ? 'LLM Server  :8001'
                : 'ASR Server  :9000'}
            </span>
            <span style={styles.muted}>
              {services[svc] === 'starting' ? 'waiting…' : services[svc]}
            </span>
          </div>
        ))}
      </div>
    </Card>
  )

  const renderStep5 = () => (
    <Card>
      <div style={styles.ghostIcon}>✅</div>
      <h1 style={styles.title}>GhostCopilot is Ready</h1>
      <p style={styles.body}>
        Start your interview. The overlay will appear once the interviewer speaks.
      </p>
      <p style={styles.sectionLabel}>Keyboard shortcuts:</p>
      <div style={styles.hotkeyTable}>
        {HOTKEYS.map(([key, desc]) => (
          <div key={key} style={styles.hotkeyRow}>
            <code style={styles.hotkeyCode}>{key}</code>
            <span style={styles.muted}>{desc}</span>
          </div>
        ))}
      </div>
      <button style={styles.primaryBtn} onClick={onComplete}>
        Start Interviewing →
      </button>
    </Card>
  )

  const steps = [renderStep1, renderStep2, renderStep3, renderStep4, renderStep5]

  return (
    <div style={styles.overlay}>
      {/* Step indicator */}
      <div style={styles.stepDots}>
        {steps.map((_, i) => (
          <div
            key={i}
            style={{
              ...styles.dot,
              background: i + 1 === step ? '#6366f1' : 'rgba(255,255,255,0.2)',
            }}
          />
        ))}
      </div>
      {steps[step - 1]()}
    </div>
  )
}

// ── Sub-components ────────────────────────────────────────────
const HwRow = ({ label, value }: { label: string; value: string }) => (
  <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0',
    borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
    <span style={{ color: '#94a3b8' }}>{label}</span>
    <span style={{ color: '#e2e8f0', fontFamily: 'monospace' }}>{value}</span>
  </div>
)

const ProgressBar = ({ label, pct, done }: { label: string; pct: number; done: boolean }) => (
  <div style={{ marginBottom: 20 }}>
    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
      <span style={{ color: '#cbd5e1', fontSize: 13 }}>{label}</span>
      <span style={{ color: done ? '#22c55e' : '#94a3b8', fontSize: 13 }}>
        {done ? '✓ Done' : `${pct}%`}
      </span>
    </div>
    <div style={{ height: 6, background: 'rgba(255,255,255,0.1)', borderRadius: 3 }}>
      <div style={{
        height: '100%', borderRadius: 3,
        width: `${pct}%`,
        background: done ? '#22c55e' : '#6366f1',
        transition: 'width 0.3s ease',
      }} />
    </div>
  </div>
)

// ── Styles ────────────────────────────────────────────────────
const styles: Record<string, React.CSSProperties> = {
  overlay: {
    width: '100vw', height: '100vh',
    display: 'flex', flexDirection: 'column',
    alignItems: 'center', justifyContent: 'center',
    background: 'rgba(10,10,16,0.97)',
    fontFamily: 'system-ui, -apple-system, sans-serif',
  },
  stepDots: {
    display: 'flex', gap: 8, marginBottom: 24,
  },
  dot: {
    width: 8, height: 8, borderRadius: '50%', transition: 'background 0.3s',
  },
  card: {
    width: 460, padding: '32px 36px',
    background: 'rgba(22,22,32,0.95)',
    border: '1px solid rgba(255,255,255,0.08)',
    borderRadius: 16,
    boxShadow: '0 24px 64px rgba(0,0,0,0.7)',
    color: '#e2e8f0',
  },
  ghostIcon: {
    fontSize: 48, textAlign: 'center', marginBottom: 16,
  },
  title: {
    fontSize: 22, fontWeight: 700, marginBottom: 12,
    color: '#f1f5f9', textAlign: 'center',
  },
  body: {
    fontSize: 14, lineHeight: 1.7, color: '#94a3b8', marginBottom: 14,
  },
  muted: {
    fontSize: 13, color: '#64748b',
  },
  infoBox: {
    display: 'flex', gap: 12, alignItems: 'flex-start',
    background: 'rgba(99,102,241,0.12)',
    border: '1px solid rgba(99,102,241,0.3)',
    borderRadius: 8, padding: '12px 14px',
    fontSize: 13, color: '#c7d2fe', marginBottom: 20,
  },
  infoIcon: { fontSize: 18, flexShrink: 0 },
  primaryBtn: {
    display: 'block', width: '100%', padding: '12px 0',
    background: '#6366f1', color: '#fff',
    border: 'none', borderRadius: 8,
    fontSize: 15, fontWeight: 600,
    cursor: 'pointer', marginTop: 24,
    transition: 'background 0.2s',
  },
  sectionLabel: {
    fontSize: 12, fontWeight: 600,
    color: '#64748b', textTransform: 'uppercase',
    letterSpacing: '0.08em', marginTop: 20, marginBottom: 10,
  },
  radioRow: {
    display: 'flex', alignItems: 'flex-start',
    padding: '10px 0', cursor: 'pointer', fontSize: 14,
  },
  badge: {
    marginLeft: 8, padding: '2px 8px',
    background: 'rgba(99,102,241,0.25)',
    color: '#a5b4fc', borderRadius: 4,
    fontSize: 11, fontWeight: 600,
  },
  hwGrid: { marginBottom: 20 },
  serviceList: { marginTop: 20, display: 'flex', flexDirection: 'column', gap: 14 },
  serviceRow: {
    display: 'flex', alignItems: 'center', gap: 14,
    padding: '10px 14px',
    background: 'rgba(255,255,255,0.04)',
    borderRadius: 8,
  },
  serviceName: { flex: 1, fontSize: 14, fontFamily: 'monospace' },
  hotkeyTable: { display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 4 },
  hotkeyRow: {
    display: 'flex', alignItems: 'center', gap: 12,
    padding: '6px 0',
    borderBottom: '1px solid rgba(255,255,255,0.05)',
  },
  hotkeyCode: {
    background: 'rgba(255,255,255,0.08)',
    padding: '3px 8px', borderRadius: 4,
    fontSize: 12, fontFamily: 'monospace',
    color: '#c7d2fe', flexShrink: 0, minWidth: 140,
  },
}
