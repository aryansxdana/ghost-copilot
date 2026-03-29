# 🔌 Interface Contracts — GhostCopilot

> This is the **single source of truth** for all inter-module communication.
> No module may change these contracts without updating this file and logging in DECISIONS_LOG.md.

---

## Network Ports (Reserved)

| Port | Service | Protocol | Module |
|------|---------|----------|--------|
| 8000 | Central Orchestrator | HTTP + WebSocket | MOD-08 |
| 8001 | LLM Inference Server (vLLM) | HTTP (OpenAI-compatible) | MOD-06 |
| 9000 | Parakeet ASR Service | WebSocket | MOD-05 |
| 9001 | Screen Capture Vision API | HTTP | MOD-10 |

---

## IC-01: Electron Frontend ↔ Orchestrator

**Transport:** WebSocket  
**URL:** `ws://localhost:8000/ws`  
**Direction:** Bidirectional

### Upstream (Frontend → Orchestrator)
Binary audio frames, 50ms chunks, 16kHz mono PCM16:
```
[BINARY FRAME: raw PCM16 bytes]
```

Control messages (JSON):
```json
{ "type": "START_SESSION", "resume_id": "string", "jd_text": "string" }
{ "type": "STOP_SESSION" }
{ "type": "TOGGLE_HOTKEY", "active": true }
```

### Downstream (Orchestrator → Frontend)
Streamed token text (JSON):
```json
{ "type": "TOKEN", "text": "string", "done": false }
{ "type": "TOKEN", "text": "", "done": true }
{ "type": "TRANSCRIPT", "speaker": "interviewer|candidate", "text": "string" }
{ "type": "STATUS", "message": "string" }
{ "type": "ERROR", "code": "string", "message": "string" }
```

---

## IC-02: Orchestrator ↔ Parakeet ASR

**Transport:** WebSocket  
**URL:** `ws://localhost:9000/v1/realtime`  
**Direction:** Bidirectional

### Upstream (Orchestrator → ASR)
```
[BINARY FRAME: raw PCM16 bytes, 16kHz, mono]
```
Start/stop control:
```json
{ "type": "START_STREAM", "sample_rate": 16000, "channels": 1 }
{ "type": "END_STREAM" }
```

### Downstream (ASR → Orchestrator)
```json
{
  "type": "PARTIAL",
  "text": "string",
  "start_ms": 1234,
  "end_ms": 5678
}
{
  "type": "FINAL",
  "text": "string",
  "words": [{"word": "string", "start_ms": 0, "end_ms": 200}],
  "speaker": "system|mic"
}
```

---

## IC-03: Orchestrator ↔ LLM Inference

**Transport:** HTTP  
**URL:** `http://localhost:8001/v1/chat/completions`  
**Protocol:** OpenAI-compatible REST API with streaming

### Request
```json
{
  "model": "qwen3-8b",
  "stream": true,
  "max_tokens": 512,
  "temperature": 0.3,
  "messages": [
    { "role": "system", "content": "string" },
    { "role": "user", "content": "string" }
  ]
}
```

### Response (SSE stream)
```
data: {"choices":[{"delta":{"content":"token"},"finish_reason":null}]}
data: {"choices":[{"delta":{},"finish_reason":"stop"}]}
data: [DONE]
```

---

## IC-04: Orchestrator ↔ RAG Store

**Transport:** Internal Python function call (same process)  
**Module:** `src/rag-context/store.py`

### Functions Exposed
```python
def load_context(resume_text: str, jd_text: str) -> str:
    """Embeds and stores resume + JD. Returns context_id."""

def retrieve_relevant(context_id: str, query: str, top_k: int = 3) -> list[str]:
    """Returns top_k relevant chunks from resume/JD for the query."""

def get_system_prompt(context_id: str) -> str:
    """Returns the pre-built system prompt with resume + JD injected."""
```

---

## IC-05: Orchestrator ↔ Screen Capture Vision

**Transport:** HTTP  
**URL:** `http://localhost:9001/analyze`  
**Method:** POST

### Request
```json
{
  "image_b64": "base64-encoded-PNG-string",
  "task": "extract_code | describe_problem"
}
```

### Response
```json
{
  "extracted_code": "string or null",
  "problem_description": "string or null",
  "language": "python | javascript | java | cpp | null",
  "errors_detected": ["string"]
}
```

---

## IC-06: Audio Capture Engine ↔ Orchestrator

**Transport:** WebSocket or named pipe  
**URL (WebSocket mode):** `ws://localhost:8000/audio-ingest`  
**Format:** Raw binary PCM16, 16kHz, mono, 50ms chunks (800 bytes per chunk)

The Rust audio module connects to the orchestrator as a **client**, pushing binary frames.

Metadata frame sent on connection:
```json
{ "type": "AUDIO_META", "source": "mic|loopback", "sample_rate": 16000, "channels": 1 }
```

---

## IC-07: VAD ↔ Orchestrator

**Transport:** Internal Python function call (Silero VAD runs inside the orchestrator process)

### Interface
```python
def process_chunk(audio_bytes: bytes, sample_rate: int = 16000) -> float:
    """Returns speech probability 0.0-1.0 for the 30ms chunk."""

def is_end_of_utterance(history: list[float], silence_ms: int = 500) -> bool:
    """Returns True if sustained silence detected, triggering flush."""
```

---

## Data Schemas

### Resume Context Object
```json
{
  "resume_id": "uuid-string",
  "raw_text": "string",
  "chunks": ["string"],
  "embeddings_stored": true
}
```

### Session State Object
```json
{
  "session_id": "uuid-string",
  "context_id": "uuid-string",
  "transcript_buffer": [
    { "speaker": "interviewer|candidate", "text": "string", "timestamp_ms": 0 }
  ],
  "last_question": "string",
  "active": true
}
```

---

## Error Codes

| Code | Meaning | Recovery |
|------|---------|---------|
| `ASR_TIMEOUT` | Parakeet did not respond in 500ms | Retry with smaller chunk |
| `LLM_OVERLOAD` | vLLM queue full | Drop oldest pending request |
| `AUDIO_DEVICE_LOST` | Audio device disconnected | Re-enumerate and reconnect |
| `VAD_INIT_FAIL` | Silero model failed to load | Fall back to energy-based VAD |
| `VISION_UNAVAILABLE` | Screen capture vision service down | Disable MOD-10 gracefully |
