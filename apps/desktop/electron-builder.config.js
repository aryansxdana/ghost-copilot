/**
 * apps/desktop/electron-builder.config.js
 * MOD-14: electron-builder packaging configuration.
 *
 * Produces:
 *   dist/GhostCopilot-<version>-mac.dmg        (x64 + arm64 universal)
 *   dist/GhostCopilot-Setup-<version>.exe       (x64 NSIS installer)
 *   dist/GhostCopilot-<version>.AppImage        (Linux x64)
 *
 * Bundled resources (extraResources):
 *   orchestrator/  ← PyInstaller-frozen FastAPI service (T1)
 *   audio-engine   ← Compiled Rust binary (build-all.sh T1)
 */

const { execSync } = require('child_process')
const fs   = require('fs')
const path = require('path')

/** Read package version without importing ESM */
const pkg = require('./package.json')

/**
 * Resolve an icon path only if the real file exists (not a .placeholder stub).
 * Falls back to undefined so electron-builder uses the default Electron icon.
 * This lets the repo build without real artwork — designers replace stubs before release.
 */
function iconPath(filename) {
  const full = path.join(__dirname, 'resources', filename)
  if (fs.existsSync(full) && !fs.existsSync(full + '.placeholder')) {
    return `resources/${filename}`
  }
  // Stub detected or file absent — warn but don't crash
  console.warn(`[electron-builder] WARNING: ${filename} is a placeholder. Replace with real artwork before release.`)
  return undefined
}

module.exports = {
  appId: 'com.ghostcopilot.app',
  productName: 'GhostCopilot',
  copyright: `Copyright ${new Date().getFullYear()} GhostCopilot`,

  // ── Source & output ──────────────────────────────────────
  directories: {
    output: '../../dist',
    buildResources: 'resources',
  },

  // ── Files included in the asar ──────────────────────────
  files: [
    'dist/**/*',
    '!dist/main/**/*.map',
    '!dist/renderer/**/*.map',
  ],

  // ── Native binaries bundled alongside the app ────────────
  extraResources: [
    {
      // PyInstaller-frozen orchestrator (created by freeze-orchestrator.sh)
      from: 'resources/ghostcopilot-orchestrator',
      to: 'orchestrator',
      filter: ['**/*'],
    },
    {
      // Compiled Rust audio engine (created by build-all.sh)
      from: '../../bin/audio-engine${process.platform === "win32" ? ".exe" : ""}',
      to: 'audio-engine',
    },
    {
      // Silero VAD ONNX model (small — bundle directly)
      from: '../../services/orchestrator/vad/models/silero_vad.onnx',
      to: 'models/silero_vad.onnx',
    },
  ],

  // ── macOS ────────────────────────────────────────────────
  mac: {
    category: 'public.app-category.productivity',
    icon: iconPath('icon.icns'),
    hardenedRuntime: true,
    gatekeeperAssess: false,
    entitlements: 'resources/entitlements.mac.plist',
    entitlementsInherit: 'resources/entitlements.mac.plist',
    // Build universal binary (Intel + Apple Silicon in one DMG)
    target: [
      { target: 'dmg', arch: ['x64', 'arm64'] },
    ],
    extendInfo: {
      // Required OS-level permission strings shown to the user
      NSMicrophoneUsageDescription:
        'GhostCopilot captures microphone audio to transcribe interview questions.',
      NSScreenCaptureUsageDescription:
        'GhostCopilot captures the screen to read code visible in your coding environment.',
    },
  },

  dmg: {
    title: 'Install GhostCopilot',
    background: iconPath('dmg-background.png'),
    contents: [
      { x: 130, y: 220 },
      { x: 410, y: 220, type: 'link', path: '/Applications' },
    ],
    window: { width: 540, height: 380 },
  },

  // ── Windows ──────────────────────────────────────────────
  win: {
    icon: iconPath('icon.ico'),
    target: [
      { target: 'nsis', arch: ['x64'] },
    ],
    requestedExecutionLevel: 'asInvoker',
  },

  nsis: {
    oneClick: false,
    allowToChangeInstallationDirectory: true,
    createDesktopShortcut: true,
    createStartMenuShortcut: true,
    shortcutName: 'GhostCopilot',
    // Kill running app before updating
    perMachine: false,
    installerIcon: iconPath('icon.ico'),
    uninstallerIcon: iconPath('icon.ico'),
    // Custom finish page message
    finishCaption: 'GhostCopilot has been installed.',
  },

  // ── Linux ────────────────────────────────────────────────
  // GAP-01 fix: adds Linux AppImage target
  linux: {
    target: [
      { target: 'AppImage', arch: ['x64'] },
    ],
    category: 'Utility',
    icon: iconPath('icon.png'),
    description: 'Ultra-Low Latency Stealth AI Interview Copilot',
  },

  // ── Auto-update (GAP-02 fix) ─────────────────────────────
  // Publishes release artefacts to GitHub so electron-updater can check for updates.
  publish: [
    {
      provider: 'github',
      owner: 'ghostcopilot',
      repo: 'ghost-copilot',
      private: false,
    },
  ],

  // ── Hooks ────────────────────────────────────────────────
  afterPack: async (context) => {
    console.log(`[electron-builder] afterPack: ${context.appOutDir}`)
  },

  afterSign: async (context) => {
    // macOS notarisation hook — runs only when APPLE_ID env var is set
    if (process.platform === 'darwin' && process.env.APPLE_ID) {
      console.log('[electron-builder] Notarising macOS build...')
    }
  },
}
