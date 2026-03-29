pub mod capture;
pub mod macos_tap;
pub mod resampler;
pub mod websocket;

use anyhow::Result;
use log::info;
use std::sync::mpsc::sync_channel;
use std::thread;

const CHANNEL_CAPACITY: usize = 512; // ~25 seconds of buffered chunks before back-pressure

/// Main entry point.  Spawns mic + loopback capture threads and two async
/// WebSocket sender tasks, then blocks until the runtime is done.
///
/// `orchestrator_url` — e.g. `"ws://localhost:8000/audio-ingest"`
pub fn run(orchestrator_url: String) {
    env_logger::init();
    info!("[audio-engine] starting — target: {}", orchestrator_url);

    let (mic_tx, mic_rx) = sync_channel::<Vec<u8>>(CHANNEL_CAPACITY);
    let (loopback_tx, loopback_rx) = sync_channel::<Vec<u8>>(CHANNEL_CAPACITY);

    let url_mic = orchestrator_url.clone();
    let url_lo = orchestrator_url.clone();

    // --- Mic capture thread ---
    let mic_tx_clone = mic_tx.clone();
    thread::spawn(move || {
        if let Err(e) = capture::start_mic_capture(mic_tx_clone) {
            log::error!("[mic] capture failed: {}", e);
        }
    });

    // --- Loopback capture thread ---
    thread::spawn(move || {
        if let Err(e) = capture::start_loopback_capture(loopback_tx) {
            log::warn!("[loopback] capture failed (continuing mic-only): {}", e);
        }
    });

    // --- Tokio runtime for async WebSocket senders ---
    let rt = tokio::runtime::Runtime::new().expect("Failed to build Tokio runtime");
    rt.block_on(async move {
        let mic_task = tokio::spawn(async move {
            let _ = websocket::connect_and_stream("mic".into(), mic_rx, url_mic).await;
        });
        let lo_task = tokio::spawn(async move {
            let _ = websocket::connect_and_stream("loopback".into(), loopback_rx, url_lo).await;
        });
        let _ = tokio::join!(mic_task, lo_task);
    });
}

// C-compatible entry point for Electron NAPI integration
#[no_mangle]
pub extern "C" fn start_capture(url_ptr: *const std::os::raw::c_char) {
    if url_ptr.is_null() {
        return;
    }
    let url = unsafe {
        std::ffi::CStr::from_ptr(url_ptr)
            .to_string_lossy()
            .into_owned()
    };
    run(url);
}
