use rubato::{Resampler, SincFixedIn, SincInterpolationType, SincInterpolationParameters, WindowFunction};
use anyhow::Result;

/// Convert any PCM-f32 buffer from `from_rate` to `to_rate`, mono output.
///
/// If the input is stereo (interleaved L/R), set `channels = 2` and this will
/// average them to mono before resampling.  For mono input set `channels = 1`.
pub fn resample(input: &[f32], from_rate: u32, to_rate: u32, channels: usize) -> Result<Vec<f32>> {
    // --- Downmix to mono first ---
    let mono: Vec<f32> = if channels == 2 {
        input
            .chunks_exact(2)
            .map(|lr| (lr[0] + lr[1]) * 0.5)
            .collect()
    } else {
        input.to_vec()
    };

    if from_rate == to_rate {
        return Ok(mono);
    }

    let ratio = to_rate as f64 / from_rate as f64;

    let params = SincInterpolationParameters {
        sinc_len: 128,
        f_cutoff: 0.95,
        interpolation: SincInterpolationType::Nearest,
        oversampling_factor: 128,
        window: WindowFunction::BlackmanHarris2,
    };

    let mut resampler = SincFixedIn::<f32>::new(
        ratio,
        2.0,          // max resample ratio relative deviation
        params,
        mono.len(),   // chunk size = entire buffer for one-shot conversion
        1,            // mono
    )?;

    let input_frame = vec![mono];
    let mut output = resampler.process(&input_frame, None)?;
    Ok(output.remove(0))
}

/// Convert a slice of f32 samples (−1.0 … +1.0) to raw PCM16 (little-endian bytes).
pub fn f32_to_pcm16(samples: &[f32]) -> Vec<u8> {
    let mut out = Vec::with_capacity(samples.len() * 2);
    for &s in samples {
        let i16_val = (s * 32767.0).clamp(-32768.0, 32767.0) as i16;
        out.extend_from_slice(&i16_val.to_le_bytes());
    }
    out
}

/// Split a flat PCM16 byte buffer into 50 ms chunks (800 bytes each at 16 kHz).
/// The last chunk is zero-padded if smaller.
pub fn into_50ms_chunks(pcm16: &[u8]) -> Vec<Vec<u8>> {
    const CHUNK: usize = 800; // 50ms × 16000 Hz × 2 bytes
    let mut chunks: Vec<Vec<u8>> = pcm16.chunks(CHUNK).map(|c| c.to_vec()).collect();
    // Pad final chunk if necessary
    if let Some(last) = chunks.last_mut() {
        if last.len() < CHUNK {
            last.resize(CHUNK, 0);
        }
    }
    chunks
}
