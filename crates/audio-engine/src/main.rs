use audio_engine::run;

fn main() {
    let url = std::env::args()
        .nth(1)
        .unwrap_or_else(|| "ws://localhost:8000/audio-ingest".to_string());

    println!("GhostCopilot Audio Engine — connecting to {}", url);
    run(url);
}
