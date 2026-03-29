
---
**DATE:** 2026-03-29
**MODULE:** MOD-09
**DECISION:** Use module-level `globalSeq` counter (not per-hook) for WebSocket sequence numbers
**RATIONALE:** A module-level counter survives React StrictMode double-mounting (which would reset a `useRef` inside the hook on the first mount). Sequence numbers only need to be monotonically increasing within a browser session, not globally unique across sessions. Module scope achieves this simply.
**ALTERNATIVES:** `useRef` counter (resets on StrictMode remount), UUID per message (overkill, large payload overhead)
**IMPACT:** MOD-09 renderer hook only

---
**DATE:** 2026-03-29
**MODULE:** MOD-09
**DECISION:** Audio relay reconnects independently of the control WebSocket
**RATIONALE:** The audio relay (`audio-relay.ts`) has its own reconnect loop on `/audio-ingest`. Coupling it to the frontend's `/ws` reconnect would introduce a single point of failure: if the control channel drops briefly but audio is fine (or vice versa), they should recover independently. Both use the same RECONNECT_DELAY_MS = 2s.
**ALTERNATIVES:** Shared reconnect gate (simpler, but one failure cascades to both)
**IMPACT:** MOD-03 (Rust audio engine), MOD-08 (orchestrator pipeline)

---
**DATE:** 2026-03-29
**MODULE:** MOD-09
**DECISION:** AUDIO_QUEUE_MAX = 200 (10 seconds of 50ms chunks)
**RATIONALE:** At 50ms per chunk, 200 slots = 10s of buffered audio. If the ASR pipeline falls more than 10s behind, the audio is too stale to be useful for real-time hints anyway. Dropping oldest (backpressure) keeps latency low. 200 items × 800 bytes ≈ 160 KB peak memory — well within budget.
**ALTERNATIVES:** Unbounded queue (OOM risk under high load), smaller buffer (pipeline has no slack for transient spikes)
**IMPACT:** MOD-04 (VAD), MOD-05 (ASR), MOD-08 (pipeline runner)

---
**DATE:** 2026-03-29
**MODULE:** MOD-13
**DECISION:** Tests auto-skip (not fail) when services are not running
**RATIONALE:** MOD-13 tests require live GPU services (Parakeet on :9000, vLLM on :8001) which are not available in a standard CI environment without GPU runners. Tests check service availability and call `pytest.skip()` rather than `pytest.fail()` to keep the suite green in environments without those services. Latency gates still FAIL when the service IS up but misses its target.
**ALTERNATIVES:** Mock all services (loses real latency signal); require services in CI (needs GPU CI runner, not in scope for this project).
**IMPACT:** All MOD-13 tests in tests/integration/

---
**DATE:** 2026-03-29
**MODULE:** MOD-13
**DECISION:** `generate_report.py` runs independently of pytest, writing LATENCY_REPORT.md directly
**RATIONALE:** The report generator needs to measure real elapsed wall-clock time with `time.perf_counter()`. Embedding this inside pytest fixtures risks measurement noise from pytest overhead (fixture setup, collection, reporting). A standalone async script keeps measurements clean and produces a deterministic Markdown file regardless of pytest version.
**ALTERNATIVES:** pytest-benchmark plugin (adds dependency, limited async support); pytest --json-report (still requires post-processing step).
**IMPACT:** tests/integration/generate_report.py, tests/LATENCY_REPORT.md

---
**DATE:** 2026-03-29
**MODULE:** MOD-13
**DECISION:** Stress test uses 2-second inter-question gap (not real-time simulation)
**RATIONALE:** A real 60-minute session at ~1 question per 2 minutes = ~30 questions. A full real-time test would take 60 minutes which is impractical in CI and agent workflows. Instead we use 30 questions × 2-second gaps = ~1 minute run time while still exercising the full pipeline 30 times, validating memory stability, connection persistence, and p95 latency distribution.
**ALTERNATIVES:** Real 60-minute gap (too slow); no gap / fire-and-forget (doesn't test session state over time, unrealistic load).
**IMPACT:** tests/integration/test_stress.py

---
**DATE:** 2026-03-29
**MODULE:** MOD-09
**DECISION:** `dispatch_message()` uses `match` statement (Python 3.10+)
**RATIONALE:** `match` is the idiomatic Python 3.10+ way to dispatch on string literals and avoids a chain of `if/elif` that is harder to read and extend. The orchestrator's `pyproject.toml` from MOD-00 requires Python ≥ 3.10.
**ALTERNATIVES:** `if/elif` chain (compatible with 3.8+, but orchestrator already requires 3.10+), dict dispatch (more flexible but obscures intent)
**IMPACT:** MOD-09 orchestrator only; requires Python ≥ 3.10 (already mandated by MOD-00)

---
**DATE:** 2026-03-29
**MODULE:** MOD-14
**DECISION:** Icon and DMG background assets are `.placeholder` stubs in the repo; real artwork is NOT committed to git
**RATIONALE:** Binary image files (`.icns`, `.ico`, `.png`) should not be committed to the repository until final artwork is approved. Stubs allow the CI build pipeline and `electron-builder.config.js` to remain valid without binary assets in source control. The `iconPath()` guard in the builder config detects stubs (by checking for a `.placeholder` sibling file) and emits a warning rather than crashing — keeping CI green throughout development.
**ALTERNATIVES:** Commit placeholder 1×1 pixel images as real icon files (harder to detect as unfinished; confusing UX in dev builds); require icons before any packaging work (blocks pipeline work on non-designer machines).
**IMPACT:** apps/desktop/resources/ — all icon and DMG background references in electron-builder.config.js

---
**DATE:** 2026-03-29
**MODULE:** MOD-14
**DECISION:** `entitlements.mac.plist` intentionally omits `com.apple.security.app-sandbox`
**RATIONALE:** GhostCopilot distributes via direct DMG (not the Mac App Store), so the App Store sandbox requirement does not apply. The frozen orchestrator must spawn child processes (Ollama, Docker daemon) and the audio loopback capture requires system-wide CoreAudio access — both are incompatible with the App Store sandbox. Hardened runtime is still applied (required for notarisation), but sandbox is omitted. This is a deliberate, documented choice, not an oversight.
**ALTERNATIVES:** Enable sandbox with temporary entitlements (unstable; Apple revokes these for store submissions); distribute via App Store (requires full sandbox compliance — incompatible with loopback audio).
**IMPACT:** apps/desktop/resources/entitlements.mac.plist, macOS DMG distribution only

---
**DATE:** 2026-03-29
**MODULE:** MOD-14
**DECISION:** Service watchdog (GAP-03) uses a 10-second poll interval with a MAX_RESTARTS=3 cap
**RATIONALE:** A 10-second watchdog interval catches orchestrator crashes within one polling cycle without hammering `/health` constantly. The 3-restart cap prevents an infinite restart loop if the orchestrator is genuinely broken (e.g. missing model file). After 3 failures the watchdog stops and logs an error, requiring the user to manually relaunch the app — this is safer than looping forever and consuming CPU.
**ALTERNATIVES:** No watchdog (crashes are permanent until user restarts app — poor UX); shorter interval e.g. 1s (excessive /health load, obscures real latency metrics); unlimited restarts (masks persistent errors).
**IMPACT:** apps/desktop/src/main/service-launcher.ts

---
**DATE:** 2026-03-29
**MODULE:** MOD-14
**DECISION:** ASR model download is routed through Docker/parakeet.cpp rather than Ollama; the IPC handler detects `asr:` prefix and skips `ollama pull`
**RATIONALE:** Parakeet TDT 0.6B is not an Ollama-compatible model. It runs via Docker (NVIDIA path) or parakeet.cpp (Apple Silicon path) as defined in MOD-05. The SetupWizard still shows an ASR progress bar, but the IPC handler immediately resolves at 100% for `asr:` prefixed model IDs, signalling that the ASR service is expected to be started separately (via Docker or the parakeet.cpp binary). The wizard's Step 4 service health check on `:9000` then confirms the ASR service is actually running.
**ALTERNATIVES:** Pull ASR model via a custom shell script spawned from IPC (adds complexity, platform differences); skip ASR from the wizard entirely (users confused why ASR isn't working).
**IMPACT:** apps/desktop/src/main/ipc-handlers.ts (setup:download-models), apps/desktop/src/renderer/components/SetupWizard.tsx

---
