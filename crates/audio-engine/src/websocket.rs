use anyhow::{Context, Result};
use futures_util::SinkExt;
use log::{error, info, warn};
use std::sync::mpsc::Receiver;
use tokio::time::{sleep, Duration};
use tokio_tungstenite::{connect_async, tungstenite::Message};
use url::Url;

/// Connect to the orchestrator WebSocket and forward audio chunks forever.
///
/// * `source`  — "mic" or "loopback"
/// * `rx`      — channel receiving 800-byte PCM16 chunks
/// * `ws_url`  — e.g. "ws://localhost:8000/audio-ingest"
pub async fn connect_and_stream(
    source: String,
    rx: Receiver<Vec<u8>>,
    ws_url: String,
) -> Result<()> {
    let meta = serde_json::json!({
        "type": "AUDIO_META",
        "source": source,
        "sample_rate": 16000,
        "channels": 1
    })
    .to_string();

    let mut backoff_secs = 1u64;

    loop {
        match connect_async(Url::parse(&ws_url)?).await {
            Ok((mut ws, _)) => {
                info!("[ws:{}] connected to {}", source, ws_url);
                backoff_secs = 1; // reset on successful connect

                // Send metadata frame first
                if let Err(e) = ws.send(Message::Text(meta.clone())).await {
                    error!("[ws:{}] failed to send metadata: {}", source, e);
                    continue;
                }

                // Stream audio chunks
                loop {
                    match rx.recv() {
                        Ok(chunk) => {
                            if let Err(e) = ws.send(Message::Binary(chunk)).await {
                                error!("[ws:{}] send error: {} — reconnecting", source, e);
                                break;
                            }
                        }
                        Err(_) => {
                            // Channel closed — capture thread exited
                            info!("[ws:{}] audio channel closed, shutting down", source);
                            return Ok(());
                        }
                    }
                }
            }
            Err(e) => {
                warn!(
                    "[ws:{}] connection failed: {} — retrying in {}s",
                    source, e, backoff_secs
                );
            }
        }

        sleep(Duration::from_secs(backoff_secs)).await;
        backoff_secs = (backoff_secs * 2).min(30); // cap at 30s
    }
}
