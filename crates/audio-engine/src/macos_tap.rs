/// macOS Audio Tap — captures system loopback via AudioHardwareCreateProcessTap.
///
/// This is a stub that compiles on macOS.  A full CoreAudio tap implementation
/// requires ObjectiveC/Swift bridging or the `coreaudio-rs` crate.  The stub
/// logs a warning and returns an empty stream so the rest of the engine still
/// compiles and runs (mic capture is unaffected).
///
/// To enable real loopback on macOS users can:
///   1. Install BlackHole virtual audio cable and select it as output.
///   2. Or wait for the full AudioHardwareCreateProcessTap FFI implementation.

use anyhow::Result;
use log::warn;

/// Attempts to create a process audio tap for system loopback.
/// Returns `Ok(())` immediately (stub) and logs a warning.
pub fn create_process_tap() -> Result<()> {
    warn!(
        "[macos_tap] Full AudioHardwareCreateProcessTap not yet implemented. \
         System loopback unavailable. Install BlackHole as a workaround."
    );
    Ok(())
}

/// Returns false — tap is not running in this stub.
pub fn is_tap_running() -> bool {
    false
}
