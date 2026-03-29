# audio-engine

Rust binary that simultaneously captures **microphone input** and **system audio loopback**, resamples both to 16 kHz mono PCM16, and streams them to the GhostCopilot orchestrator over WebSocket.

## Quick Start

```bash
# Build (release)
cargo build --release

# Run (default URL)
./target/release/audio-engine

# Run (custom URL)
./target/release/audio-engine ws://localhost:8000/audio-ingest
```

## Platform Notes

| Platform | Mic | Loopback |
|----------|-----|----------|
| Windows  | ✅ WASAPI default input | ✅ WASAPI loopback on default output device |
| macOS    | ✅ CoreAudio default input | ⚠️ Stub — install [BlackHole](https://github.com/ExistentialAudio/BlackHole) as a workaround |
| Linux    | ✅ PipeWire/ALSA default input | ✅ PipeWire monitor source |

### macOS Microphone Permission
Add to your Electron app's `Info.plist`:
```xml
<key>NSMicrophoneUsageDescription</key>
<string>GhostCopilot needs mic access to transcribe your speech.</string>
```

## Output Format (IC-06)

On connect the engine sends a JSON metadata frame:
```json
{ "type": "AUDIO_META", "source": "mic", "sample_rate": 16000, "channels": 1 }
```

Then streams **binary WebSocket frames**:
- Each frame: **800 bytes** = 50 ms × 16 000 Hz × 2 bytes (PCM16 little-endian)
- Frame rate: ~20 frames/second per source (mic + loopback = 2 connections)

## Reconnection

If the orchestrator is unavailable or drops the connection, the engine retries with **exponential backoff** (1s → 2s → 4s … max 30s).

## Environment

```
RUST_LOG=info   # or debug/warn/error
```
