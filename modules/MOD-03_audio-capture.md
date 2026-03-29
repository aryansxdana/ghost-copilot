# MOD-03: Audio Capture Engine (Rust/cpal)

## Module Identity
- **ID:** MOD-03
- **Status:** NOT_STARTED
- **Dependencies:** MOD-00 (Rust crate scaffolded)
- **Dependents:** MOD-04 (VAD reads from this), MOD-08 (orchestrator receives audio from this)

## Mission
Build a Rust binary/library that simultaneously captures:
1. **Microphone input** (candidate's voice)
2. **System audio loopback** (interviewer's voice from speakers)

Both streams are captured at 16kHz mono PCM16, chunked into 50ms packets, and forwarded to the orchestrator via WebSocket (IC-06).

---

## Context (Self-Contained)

### Why Rust?
- **Zero garbage collection pauses**: Python's GC can introduce 5-50ms pauses. For audio streaming these are catastrophic.
- **Direct OS audio API access**: cpal abstracts WASAPI (Windows), CoreAudio (macOS), ALSA/PipeWire (Linux) with a unified API.
- **Deterministic 50ms chunks**: Rust's thread scheduling provides consistent chunk sizes.

### The Loopback Challenge
- **Windows (WASAPI)**: cpal exposes a loopback device automatically. `cpal::default_host().default_output_device()` can be opened with the `WASAPI_LOOPBACK` share mode to capture what's playing.
- **macOS (CoreAudio)**: Requires creating an Audio Tap via `AudioHardwareCreateProcessTap`. This is complex but avoids requiring the user to install BlackHole virtual audio cable.
- **Linux (PipeWire)**: PipeWire supports loopback monitors natively. The monitor source of the default sink is accessible via cpal.

### Output Contract (IC-06)
The engine connects as a WebSocket **client** to `ws://localhost:8000/audio-ingest`.
- On connect: sends JSON metadata frame: `{ "type": "AUDIO_META", "source": "mic|loopback", "sample_rate": 16000, "channels": 1 }`
- Then: streams raw binary PCM16 at 50ms intervals (800 bytes per chunk at 16kHz)

---

## Files to Create

```
crates/audio-engine/
├── src/
│   ├── lib.rs              ← Library entry point
│   ├── capture.rs          ← Core cpal capture logic
│   ├── resampler.rs        ← Sample rate conversion to 16kHz
│   ├── websocket.rs        ← WebSocket client for sending to orchestrator
│   └── macos_tap.rs        ← macOS Audio Tap implementation
├── Cargo.toml
└── README.md               ← Usage instructions for other modules
```

---

## Implementation Tasks

- [ ] **T1** — Update `crates/audio-engine/Cargo.toml` with these dependencies:
  ```toml
  [dependencies]
  cpal = "0.15"
  tokio = { version = "1", features = ["full"] }
  tokio-tungstenite = "0.23"
  futures-util = "0.3"
  rubato = "0.15"          # For resampling to 16kHz
  serde = { version = "1", features = ["derive"] }
  serde_json = "1"
  anyhow = "1"
  log = "0.4"
  env_logger = "0.11"

  [lib]
  crate-type = ["cdylib", "rlib"]
  ```

- [ ] **T2** — Create `crates/audio-engine/src/resampler.rs`:
  - Wraps the `rubato` crate to convert any input sample rate to 16000Hz
  - Function: `pub fn resample(input: &[f32], from_rate: u32, to_rate: u32) -> Vec<f32>`
  - Converts stereo to mono by averaging L+R channels: `mono[i] = (L[i] + R[i]) / 2.0`
  - Converts f32 samples to PCM16 (i16): `(sample * 32767.0).clamp(-32768.0, 32767.0) as i16`

- [ ] **T3** — Create `crates/audio-engine/src/websocket.rs`:
  - Async function: `pub async fn connect_and_stream(source: &str, rx: Receiver<Vec<u8>>, ws_url: &str)`
  - Connects to `ws_url`, sends metadata JSON frame first
  - Then loops: receives binary chunks from `rx` channel, sends as binary WebSocket frames
  - Reconnects automatically if connection drops (exponential backoff: 1s/2s/4s)

- [ ] **T4** — Create `crates/audio-engine/src/capture.rs`:
  - Function: `pub fn start_mic_capture(tx: SyncSender<Vec<u8>>, target_rate: u32)`
    - Gets default input device via `cpal::default_host().default_input_device()`
    - Builds input stream, resamples to 16kHz mono PCM16
    - Sends 50ms chunks (800 bytes) to `tx`
  - Function: `pub fn start_loopback_capture(tx: SyncSender<Vec<u8>>, target_rate: u32)`
    - On Windows: enumerate hosts to find WASAPI, get default output device, open with loopback config
    - On macOS: call `macos_tap::create_process_tap()`, capture from tap
    - On Linux: get default output device monitor (PipeWire)
    - Same resampling + chunking as mic capture

- [ ] **T5** — Create `crates/audio-engine/src/macos_tap.rs` (macOS only, `#[cfg(target_os = "macos")]`):
  - Use `core_audio_sys` or raw `AudioHardwareCreateProcessTap` FFI calls
  - Creates a tap on the system default output process
  - Returns a stream of f32 audio samples

- [ ] **T6** — Create `crates/audio-engine/src/lib.rs`:
  - Exports a `pub fn run(orchestrator_url: String)` async function
  - Spawns two threads: mic capture and loopback capture
  - Each thread sends chunks to its own WebSocket sender (one connection per source)
  - Also provides a C-compatible entry point for NAPI if Electron integration is needed:
    ```rust
    #[no_mangle]
    pub extern "C" fn start_capture(url_ptr: *const c_char) { ... }
    ```

- [ ] **T7** — Create `crates/audio-engine/README.md` documenting:
  - How to run as standalone binary: `cargo run -- --url ws://localhost:8000/audio-ingest`
  - Platform-specific setup requirements (especially macOS mic permissions)
  - The binary PCM16 output format

- [ ] **T8** — Add build script `scripts/build-audio-engine.sh`:
  ```bash
  cd crates/audio-engine
  cargo build --release
  cp target/release/audio-engine ../../bin/audio-engine
  ```

- [ ] **T9** — Test: run the binary, verify WebSocket frames arrive at a test echo server on port 8000.

- [ ] **T10** — Update `MODULE_STATUS.md`.

---

## Platform Notes

### macOS Permissions
The app must request microphone permission via `NSMicrophoneUsageDescription` in the Electron app's `Info.plist`. The audio engine itself will get a permission error if not granted — it must handle this gracefully with a clear error message.

### Windows Exclusive Mode
Some audio drivers put devices in exclusive mode. The WASAPI loopback fallback: if default output loopback fails, enumerate `cpal::available_hosts()` for WASAPI explicitly.

---

## Acceptance Criteria

- [ ] AC1: Running the binary produces continuous WebSocket frames to a test server.
- [ ] AC2: Frames arrive consistently at 50ms intervals (±5ms jitter acceptable).
- [ ] AC3: Each frame is exactly 800 bytes (50ms × 16000Hz × 2 bytes per sample).
- [ ] AC4: Decoded PCM16 audio from mic captures the user's voice (audible when decoded).
- [ ] AC5: Decoded PCM16 audio from loopback captures system audio (e.g., a YouTube video playing).
- [ ] AC6: If loopback device is unavailable, the binary logs a warning but mic capture continues.

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-03 — Audio Capture Engine (Rust/cpal)
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- crates/audio-engine/src/ (all .rs files)
- Binary at bin/audio-engine

LOOPBACK TEST: [Working on Windows: YES/NO] [Working on macOS: YES/NO]
CHUNK CONSISTENCY: [50ms ± Xms]

NEXT MODULES UNLOCKED: MOD-04 (VAD, depends on audio format knowledge)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-04 — Voice Activity Detection (Silero VAD).

MOD-03 is complete. The audio engine sends binary PCM16 chunks (800 bytes = 50ms at 16kHz)
to ws://localhost:8000/audio-ingest. The orchestrator must process these with VAD.

The VAD logic runs INSIDE the orchestrator Python process (not as a separate service).
It is implemented in services/orchestrator/ and integrated in MOD-08.
Your job is to build the standalone VAD module that MOD-08 will import.

Before starting:
1. Read: AGENT_PROTOCOL.md
2. Read: INTERFACES.md (IC-07 defines your function interface)
3. Read: modules/MOD-04_vad.md

Complete all tasks, meet acceptance criteria, output the Handoff Prompt.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
