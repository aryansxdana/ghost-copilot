/**
 * scripts/postinstall.js
 * Runs after `npm install` in apps/desktop.
 * Verifies that the required native binaries exist if this is a production build.
 */

const fs   = require('fs')
const path = require('path')

const REPO_ROOT  = path.resolve(__dirname, '..')
const PROD_CHECKS = [
  path.join(REPO_ROOT, 'bin', process.platform === 'win32' ? 'audio-engine.exe' : 'audio-engine'),
]

// Only enforce binary presence in CI / production build environments
const isCI = process.env.CI || process.env.GHOST_ENV === 'production'
if (!isCI) process.exit(0)

let allOk = true
for (const p of PROD_CHECKS) {
  if (!fs.existsSync(p)) {
    console.warn(`[postinstall] Missing binary: ${p}`)
    console.warn('[postinstall] Run: bash scripts/build-all.sh')
    allOk = false
  }
}

if (allOk) {
  console.log('[postinstall] All required binaries present ✅')
}
