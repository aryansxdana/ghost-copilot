use crate::resampler::{f32_to_pcm16, into_50ms_chunks, resample};
use anyhow::{Context, Result};
use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use log::{error, info, warn};
use std::sync::mpsc::{sync_channel, SyncSender};

const TARGET_RATE: u32 = 16_000;
const CHANNEL_BUFFER: usize = 512; // chunks in channel before back-pressure

// ─── Microphone ────────────────────────────────────────────────────────────────

/// Start capturing from the default microphone.
/// Sends 50ms PCM16 chunks (800 bytes each) to `tx`.
pub fn start_mic_capture(tx: SyncSender<Vec<u8>>) -> Result<()> {
    let host = cpal::default_host();
    let device = host
        .default_input_device()
        .context("No default input device found")?;

    info!("[mic] Using device: {}", device.name().unwrap_or_default());

    let config = device.default_input_config()?;
    let sample_rate = config.sample_rate().0;
    let channels = config.channels() as usize;

    let tx_clone = tx.clone();
    let mut carry: Vec<f32> = Vec::new();

    let stream = device.build_input_stream(
        &config.into(),
        move |data: &[f32], _| {
            carry.extend_from_slice(data);
            // Process in blocks that map to ~50ms at the native rate
            let block = (sample_rate as usize * channels * 50) / 1000;
            while carry.len() >= block {
                let chunk_f32: Vec<f32> = carry.drain(..block).collect();
                match resample(&chunk_f32, sample_rate, TARGET_RATE, channels) {
                    Ok(resampled) => {
                        let pcm16 = f32_to_pcm16(&resampled);
                        for c in into_50ms_chunks(&pcm16) {
                            let _ = tx_clone.try_send(c);
                        }
                    }
                    Err(e) => error!("[mic] resample error: {}", e),
                }
            }
        },
        |e| error!("[mic] stream error: {}", e),
        None,
    )?;

    stream.play()?;
    info!("[mic] capture started at {}Hz × {} ch", sample_rate, channels);

    // Keep stream alive — block this thread forever (called in a dedicated thread)
    std::thread::park();
    Ok(())
}

// ─── Loopback ──────────────────────────────────────────────────────────────────

/// Start capturing system audio loopback.
/// Sends 50ms PCM16 chunks (800 bytes each) to `tx`.
///
/// Platform behaviour:
///   Windows  — WASAPI loopback via cpal default output device
///   macOS    — stub warning (see macos_tap.rs)
///   Linux    — PipeWire/PulseAudio monitor source
pub fn start_loopback_capture(tx: SyncSender<Vec<u8>>) -> Result<()> {
    #[cfg(target_os = "macos")]
    {
        crate::macos_tap::create_process_tap()?;
        warn!("[loopback] macOS loopback unavailable — mic-only mode");
        return Ok(());
    }

    #[cfg(not(target_os = "macos"))]
    {
        _start_loopback_platform(tx)
    }
}

#[cfg(not(target_os = "macos"))]
fn _start_loopback_platform(tx: SyncSender<Vec<u8>>) -> Result<()> {
    // On Windows: use WASAPI loopback
    // On Linux: cpal will pick up the PipeWire/PulseAudio monitor source
    // when we open the default OUTPUT device as an input stream.
    let host = {
        #[cfg(target_os = "windows")]
        {
            // Prefer WASAPI for loopback support
            cpal::host_from_id(cpal::available_hosts()
                .into_iter()
                .find(|h| h.name() == "WASAPI")
                .unwrap_or(cpal::default_host().id()))
                .unwrap_or(cpal::default_host())
        }
        #[cfg(not(target_os = "windows"))]
        {
            cpal::default_host()
        }
    };

    // Get the default output device — on WASAPI this supports loopback,
    // on PipeWire/PulseAudio the monitor source is accessible this way.
    let device = match host.default_output_device() {
        Some(d) => d,
        None => {
            warn!("[loopback] No output device found — loopback disabled");
            return Ok(());
        }
    };

    info!("[loopback] Using device: {}", device.name().unwrap_or_default());

    let config = match device.default_output_config() {
        Ok(c) => c,
        Err(e) => {
            warn!("[loopback] Cannot get output config: {} — loopback disabled", e);
            return Ok(());
        }
    };

    let sample_rate = config.sample_rate().0;
    let channels = config.channels() as usize;
    let mut carry: Vec<f32> = Vec::new();

    let stream = device.build_input_stream(
        &config.into(),
        move |data: &[f32], _| {
            carry.extend_from_slice(data);
            let block = (sample_rate as usize * channels * 50) / 1000;
            while carry.len() >= block {
                let chunk_f32: Vec<f32> = carry.drain(..block).collect();
                match resample(&chunk_f32, sample_rate, TARGET_RATE, channels) {
                    Ok(resampled) => {
                        let pcm16 = f32_to_pcm16(&resampled);
                        for c in into_50ms_chunks(&pcm16) {
                            let _ = tx.try_send(c);
                        }
                    }
                    Err(e) => error!("[loopback] resample error: {}", e),
                }
            }
        },
        |e| {
            warn!("[loopback] stream error: {} (device may not support loopback)", e);
        },
        None,
    )?;

    stream.play()?;
    info!("[loopback] capture started at {}Hz × {} ch", sample_rate, channels);

    std::thread::park();
    Ok(())
}
