# MOD-08: Central Orchestrator (FastAPI)

## Module Identity
- **ID:** MOD-08
- **Status:** NOT_STARTED
- **Dependencies:** MOD-04 (VAD), MOD-05 (ASR service), MOD-06 (LLM service), MOD-07 (RAG store)
- **Dependents:** MOD-09 (WebSocket layer is implemented here), MOD-12 (control IPC)

## Mission
Build the central nervous system of GhostCopilot — a FastAPI async server that:
1. Accepts audio from the Rust audio engine (IC-06)
2. Runs VAD to detect utterance boundaries (IC-07)
3. Sends complete utterances to Parakeet ASR (IC-02)
4. Builds prompts with RAG context (IC-04) and queries the LLM (IC-03)
5. Streams response tokens back to the Electron frontend (IC-01)

All of this happens asynchronously with < 500ms end-to-end latency.

---

## Context (Self-Contained)

### The Event Loop
```
[Audio Frame In]
      ↓
 VAD.ingest() → speech_prob
      ↓
 if EOT detected:
      flush audio buffer → PCM bytes
      ↓
 send to ASR WebSocket → wait for FINAL
      ↓
 append transcript to session
      ↓
 heuristic: is this a question?
      ↓ (yes)
 retrieve_relevant(query=transcript)
      ↓
 build_prompt(system + context + transcript)
      ↓
 stream POST to vLLM
      ↓
 broadcast tokens to frontend WebSocket
```

### Sessions
Each connected Electron client is a "session" with:
- `session_id`: UUID
- `context_id`: from RAG store (loaded when START_SESSION received)
- `transcript_buffer`: list of (speaker, text, timestamp)
- `audio_buffers`: {mic: UtteranceBuffer, loopback: UtteranceBuffer}

### Concurrency Model
- FastAPI + uvicorn with asyncio event loop
- Audio ingestion: `asyncio.Queue` per session, fed by WebSocket handlers
- ASR calls: `asyncio.create_task()` — non-blocking
- LLM streaming: `asyncio.StreamReader`-like pattern with SSE

---

## Files to Create

```
services/orchestrator/
├── main.py                ← FastAPI app entry point
├── session.py             ← Session state management
├── pipeline.py            ← Core async event loop (audio → ASR → LLM → WS)
├── asr_client.py          ← WebSocket client for Parakeet
├── llm_client.py          ← HTTP streaming client for vLLM
├── question_detector.py   ← Heuristic to decide when to trigger LLM
└── config.py              ← Reads .env variables
```

---

## Implementation Tasks

- [ ] **T1** — Create `services/orchestrator/config.py`:
  ```python
  import os
  from dotenv import load_dotenv
  load_dotenv()

  ORCHESTRATOR_PORT = int(os.getenv("ORCHESTRATOR_PORT", 8000))
  LLM_URL = f"http://localhost:{os.getenv('LLM_PORT', 8001)}/v1/chat/completions"
  LLM_MODEL = os.getenv("LLM_MODEL_ALIAS", "qwen3-8b")
  ASR_URL = f"ws://localhost:{os.getenv('ASR_PORT', 9000)}/v1/realtime"
  VAD_SILENCE_MS = int(os.getenv("VAD_SILENCE_THRESHOLD_MS", 500))
  VAD_THRESHOLD = float(os.getenv("VAD_SPEECH_THRESHOLD", 0.5))
  RAG_TOP_K = int(os.getenv("RAG_TOP_K", 3))
  ```

- [ ] **T2** — Create `services/orchestrator/session.py`:
  ```python
  from dataclasses import dataclass, field
  from typing import Optional
  import asyncio

  @dataclass
  class TranscriptEntry:
      speaker: str  # 'interviewer' | 'candidate'
      text: str
      timestamp_ms: int

  @dataclass
  class Session:
      session_id: str
      context_id: Optional[str] = None
      transcript: list[TranscriptEntry] = field(default_factory=list)
      active: bool = True
      frontend_ws: Optional[object] = None  # WebSocket connection

  class SessionManager:
      def __init__(self):
          self._sessions: dict[str, Session] = {}

      def create(self, session_id: str) -> Session:
          s = Session(session_id=session_id)
          self._sessions[session_id] = s
          return s

      def get(self, session_id: str) -> Optional[Session]:
          return self._sessions.get(session_id)

      def delete(self, session_id: str):
          self._sessions.pop(session_id, None)

  session_manager = SessionManager()
  ```

- [ ] **T3** — Create `services/orchestrator/asr_client.py`:
  ```python
  import asyncio, json, websockets
  from .config import ASR_URL

  async def transcribe_utterance(audio_bytes: bytes) -> str:
      """Send audio bytes to Parakeet ASR, return transcript text."""
      async with websockets.connect(ASR_URL) as ws:
          await ws.send(json.dumps({"type": "START_STREAM", "sample_rate": 16000, "channels": 1}))
          # Send audio in 800-byte chunks
          for i in range(0, len(audio_bytes), 800):
              await ws.send(audio_bytes[i:i+800])
          await ws.send(json.dumps({"type": "END_STREAM"}))
          
          async for msg in ws:
              data = json.loads(msg)
              if data.get("type") == "FINAL":
                  return data.get("text", "")
      return ""
  ```

- [ ] **T4** — Create `services/orchestrator/llm_client.py`:
  ```python
  import httpx, asyncio
  from typing import AsyncGenerator
  from .config import LLM_URL, LLM_MODEL

  async def stream_completion(messages: list[dict]) -> AsyncGenerator[str, None]:
      """Streams tokens from vLLM. Yields each token string."""
      async with httpx.AsyncClient(timeout=30.0) as client:
          async with client.stream("POST", LLM_URL, json={
              "model": LLM_MODEL,
              "stream": True,
              "max_tokens": 512,
              "temperature": 0.3,
              "messages": messages
          }) as response:
              async for line in response.aiter_lines():
                  if line.startswith("data: ") and line != "data: [DONE]":
                      data = json.loads(line[6:])
                      token = data["choices"][0]["delta"].get("content", "")
                      if token:
                          yield token
  ```

- [ ] **T5** — Create `services/orchestrator/question_detector.py`:
  ```python
  QUESTION_INDICATORS = [
      "?", "how would you", "can you explain", "walk me through",
      "describe", "tell me about", "what is", "what are",
      "implement", "write a", "solve", "difference between",
      "why would", "when would", "have you ever"
  ]

  def is_question_or_prompt(text: str) -> bool:
      """Heuristic: returns True if text looks like an interview question."""
      text_lower = text.lower().strip()
      if text_lower.endswith("?"):
          return True
      if len(text_lower.split()) < 4:  # Too short to be a question
          return False
      return any(indicator in text_lower for indicator in QUESTION_INDICATORS)
  ```

- [ ] **T6** — Create `services/orchestrator/pipeline.py` — the core async pipeline:
  ```python
  import asyncio, json, time
  from .vad.utterance_buffer import UtteranceBuffer
  from .asr_client import transcribe_utterance
  from .llm_client import stream_completion
  from .question_detector import is_question_or_prompt
  from .rag.store import retrieve_relevant, get_system_prompt
  from .session import Session

  async def process_audio_stream(session: Session, audio_queue: asyncio.Queue):
      """
      Main processing loop for a session.
      Reads audio from queue, runs VAD, triggers ASR+LLM pipeline.
      """
      mic_buf = UtteranceBuffer()
      loop_buf = UtteranceBuffer()

      while session.active:
          try:
              source, chunk = await asyncio.wait_for(audio_queue.get(), timeout=1.0)
          except asyncio.TimeoutError:
              continue

          buf = mic_buf if source == "mic" else loop_buf
          _, is_eou = buf.ingest_50ms(chunk)

          if is_eou:
              audio_bytes = buf.flush()
              if len(audio_bytes) < 1600:  # Skip < 100ms of audio
                  continue

              speaker = "candidate" if source == "mic" else "interviewer"
              
              # ASR: transcribe the utterance
              try:
                  text = await asyncio.wait_for(transcribe_utterance(audio_bytes), timeout=2.0)
              except asyncio.TimeoutError:
                  await _send_to_frontend(session, {"type": "ERROR", "code": "ASR_TIMEOUT", "message": "Transcription timed out"})
                  continue

              if not text.strip():
                  continue

              # Add to session transcript
              entry = {"speaker": speaker, "text": text, "timestamp_ms": int(time.time() * 1000)}
              session.transcript.append(entry)
              
              # Send transcript to frontend
              await _send_to_frontend(session, {"type": "TRANSCRIPT", "speaker": speaker, "text": text})

              # Only trigger LLM if interviewer spoke and it looks like a question
              if speaker == "interviewer" and is_question_or_prompt(text):
                  asyncio.create_task(_trigger_llm(session, text))

  async def _trigger_llm(session: Session, question: str):
      """Build prompt from RAG context + transcript and stream LLM response."""
      if not session.context_id:
          return

      # Get relevant context chunks
      relevant = retrieve_relevant(session.context_id, question, top_k=3)
      context_text = "\n".join(f"- {c}" for c in relevant)

      # Build messages
      system_prompt = get_system_prompt(session.context_id)
      transcript_str = "\n".join(
          f"{'Interviewer' if e['speaker']=='interviewer' else 'You'}: {e['text']}"
          for e in session.transcript[-10:]  # Last 10 turns
      )

      messages = [
          {"role": "system", "content": system_prompt},
          {"role": "user", "content": f"RELEVANT BACKGROUND:\n{context_text}\n\nCONVERSATION:\n{transcript_str}\n\nCurrent question: {question}\n\nProvide bullet-point hints:"}
      ]

      # Stream tokens to frontend
      async for token in stream_completion(messages):
          await _send_to_frontend(session, {"type": "TOKEN", "text": token, "done": False})
      await _send_to_frontend(session, {"type": "TOKEN", "text": "", "done": True})

  async def _send_to_frontend(session: Session, message: dict):
      if session.frontend_ws:
          try:
              await session.frontend_ws.send_json(message)
          except Exception:
              pass  # Frontend may have disconnected
  ```

- [ ] **T7** — Create `services/orchestrator/main.py` — the FastAPI app:
  ```python
  import asyncio, json, uuid
  from fastapi import FastAPI, WebSocket, WebSocketDisconnect
  from .session import session_manager
  from .pipeline import process_audio_stream
  from .rag.store import load_context

  app = FastAPI(title="GhostCopilot Orchestrator")

  @app.websocket("/ws")
  async def frontend_ws(websocket: WebSocket):
      await websocket.accept()
      session_id = str(uuid.uuid4())
      session = session_manager.create(session_id)
      session.frontend_ws = websocket
      audio_queue = asyncio.Queue(maxsize=500)
      pipeline_task = asyncio.create_task(process_audio_stream(session, audio_queue))
      
      try:
          while True:
              data = await websocket.receive()
              if "text" in data:
                  msg = json.loads(data["text"])
                  if msg["type"] == "START_SESSION":
                      cid = load_context(msg.get("resume_id",""), msg.get("jd_text",""))
                      session.context_id = cid
                      await websocket.send_json({"type": "STATUS", "message": "Session started"})
                  elif msg["type"] == "STOP_SESSION":
                      session.active = False
              # Binary audio is handled via /audio-ingest endpoint
      except WebSocketDisconnect:
          session.active = False
          pipeline_task.cancel()
          session_manager.delete(session_id)

  @app.websocket("/audio-ingest")
  async def audio_ingest_ws(websocket: WebSocket):
      """Receives binary audio from Rust audio engine."""
      await websocket.accept()
      source = "unknown"
      # Get active session (simplified: use first active session)
      
      try:
          while True:
              data = await websocket.receive()
              if "text" in data:
                  meta = json.loads(data["text"])
                  source = meta.get("source", "unknown")
              elif "bytes" in data:
                  # Route to active session's audio queue
                  for session in session_manager._sessions.values():
                      if session.active and hasattr(session, '_audio_queue'):
                          await session._audio_queue.put((source, data["bytes"]))
      except WebSocketDisconnect:
          pass

  if __name__ == "__main__":
      import uvicorn
      from .config import ORCHESTRATOR_PORT
      uvicorn.run(app, host="0.0.0.0", port=ORCHESTRATOR_PORT)
  ```

- [ ] **T8** — Update `MODULE_STATUS.md`.

---

## Acceptance Criteria

- [ ] AC1: Orchestrator starts without errors: `python -m services.orchestrator.main`
- [ ] AC2: Frontend WebSocket connects and receives a STATUS message on START_SESSION.
- [ ] AC3: Sending a mock audio chunk (800 bytes of silence) to `/audio-ingest` doesn't crash the server.
- [ ] AC4: Sending a mock FINAL transcript "Tell me about your experience with Python" triggers a non-empty LLM streaming response.
- [ ] AC5: The full pipeline (audio → VAD → ASR → LLM → frontend) completes within 500ms on test hardware.

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-08 — Central Orchestrator (FastAPI)
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- services/orchestrator/main.py
- services/orchestrator/pipeline.py
- services/orchestrator/session.py
- services/orchestrator/asr_client.py
- services/orchestrator/llm_client.py
- services/orchestrator/question_detector.py
- services/orchestrator/config.py

PIPELINE LATENCY (VAD→ASR→LLM→Frontend): [Xms]

NEXT MODULES UNLOCKED: MOD-09 (WebSocket Layer), MOD-11 (Prompt Engineering)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTIONS (2 parallel agents):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

AGENT A → MOD-09:
Your assignment is MOD-09 — WebSocket Communication Layer.
MOD-08 orchestrator is running at localhost:8000.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-09_websocket-layer.md

AGENT B → MOD-11:
Your assignment is MOD-11 — System Prompt & Response Formatter.
MOD-07 (RAG) and MOD-08 (Orchestrator) are complete.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-11_prompt-engineering.md
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
