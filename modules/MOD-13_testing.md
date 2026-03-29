# MOD-13: Integration & Latency Testing

## Module Identity
- **ID:** MOD-13
- **Status:** NOT_STARTED
- **Dependencies:** ALL prior modules (MOD-00 through MOD-12) must be DONE
- **Dependents:** MOD-14 (packaging only happens after all tests pass)

## Mission
Run end-to-end integration tests that validate the complete pipeline works correctly and measures latency at every stage. This module exists to prove the system meets the sub-500ms end-to-end latency target and handles edge cases gracefully.

---

## Context (Self-Contained)

### What You Are Testing
The full pipeline flow:
```
Mock audio input (WAV file)
  → Audio engine WebSocket (IC-06)
    → VAD detects utterance end
      → Parakeet ASR transcribes (IC-02)
        → Question classifier (MOD-11)
          → RAG retrieves context (IC-04)
            → LLM generates response (IC-03)
              → Tokens stream to frontend WebSocket (IC-01)
                → UI renders bullet points
```

### Latency Target
| Stage | Target | Hard Limit |
|-------|--------|-----------|
| VAD per 30ms chunk | < 1ms | 5ms |
| Audio dispatch to ASR | < 50ms | 100ms |
| ASR (10s audio chunk) | < 35ms | 500ms |
| LLM Time-to-First-Token | < 200ms | 500ms |
| WebSocket delivery | < 10ms | 30ms |
| **Total end-to-end** | **< 500ms** | **1000ms** |

---

## Files to Create

```
tests/
├── integration/
│   ├── test_full_pipeline.py     ← End-to-end pipeline test
│   ├── test_latency_profile.py   ← Latency measurement at each stage
│   ├── test_stealth.py           ← Screen capture exclusion test (manual)
│   └── test_stress.py            ← 60-minute session simulation
├── fixtures/
│   ├── sample_speech_5s.wav      ← 5-second clear English speech
│   ├── sample_speech_silence.wav ← Speech followed by silence
│   ├── sample_coding_screen.png  ← Screenshot for vision test
│   └── sample_resume.txt         ← Test resume text
└── conftest.py                   ← pytest fixtures and shared setup
```

---

## Implementation Tasks

### Setup

- [ ] **T1** — Create `tests/conftest.py`:
  ```python
  import pytest, asyncio, httpx, websockets, json
  from pathlib import Path

  ORCHESTRATOR_WS = "ws://localhost:8000/ws"
  ORCHESTRATOR_HTTP = "http://localhost:8000"
  ASR_WS = "ws://localhost:9000/v1/realtime"
  LLM_HTTP = "http://localhost:8001/v1/chat/completions"
  FIXTURES = Path(__file__).parent / "fixtures"

  @pytest.fixture(scope="session")
  def sample_speech_bytes():
      import wave
      with wave.open(str(FIXTURES / "sample_speech_5s.wav"), 'rb') as f:
          return f.readframes(f.getnframes())

  @pytest.fixture(scope="session")
  def sample_resume():
      return (FIXTURES / "sample_resume.txt").read_text()
  ```

- [ ] **T2** — Create test fixture files:
  - `tests/fixtures/sample_resume.txt`: A realistic 400-word software engineer resume
  - `tests/fixtures/sample_speech_5s.wav`: Use Python `wave` + numpy to generate a 5-second sine wave at 440Hz, 16kHz, mono, PCM16 — simulates voice
  - Script to generate: `python tests/fixtures/generate_fixtures.py`

  ```python
  # tests/fixtures/generate_fixtures.py
  import wave, numpy as np, struct

  def generate_speech_wav(filename, duration_s=5, freq=440, sample_rate=16000):
      t = np.linspace(0, duration_s, int(sample_rate * duration_s))
      # Modulate to simulate speech-like amplitude variation
      amplitude = np.sin(2 * np.pi * 0.5 * t) * 0.5 + 0.5
      signal = (np.sin(2 * np.pi * freq * t) * amplitude * 32767).astype(np.int16)
      with wave.open(filename, 'w') as f:
          f.setnchannels(1); f.setsampwidth(2); f.setframerate(sample_rate)
          f.writeframes(signal.tobytes())
  
  generate_speech_wav("sample_speech_5s.wav")
  ```

### Stage-by-Stage Latency Tests

- [ ] **T3** — Create `tests/integration/test_latency_profile.py`:

  ```python
  import pytest, asyncio, time, httpx, websockets, json
  from tests.conftest import *

  @pytest.mark.asyncio
  async def test_vad_latency():
      """VAD must process a 30ms chunk in < 1ms."""
      from services.orchestrator.vad.silero_vad import SileroVAD
      import numpy as np
      vad = SileroVAD()
      chunk_30ms = (np.zeros(480, dtype=np.int16)).tobytes()
      
      times = []
      for _ in range(100):
          t0 = time.perf_counter()
          vad.process_chunk(chunk_30ms)
          times.append((time.perf_counter() - t0) * 1000)
      
      avg = sum(times) / len(times)
      assert avg < 1.0, f"VAD avg latency {avg:.2f}ms exceeds 1ms target"
      print(f"VAD avg: {avg:.3f}ms, max: {max(times):.3f}ms")

  @pytest.mark.asyncio
  async def test_asr_latency(sample_speech_bytes):
      """Parakeet ASR must respond within 500ms for 5s audio."""
      t0 = time.perf_counter()
      async with websockets.connect(ASR_WS) as ws:
          await ws.send(json.dumps({"type": "START_STREAM", "sample_rate": 16000, "channels": 1}))
          for i in range(0, len(sample_speech_bytes), 800):
              await ws.send(sample_speech_bytes[i:i+800])
          await ws.send(json.dumps({"type": "END_STREAM"}))
          async for msg in ws:
              data = json.loads(msg)
              if data.get("type") == "FINAL":
                  elapsed = (time.perf_counter() - t0) * 1000
                  print(f"ASR latency: {elapsed:.1f}ms, text: '{data.get('text','')[:50]}'")
                  assert elapsed < 500, f"ASR latency {elapsed:.1f}ms exceeds 500ms"
                  return
      pytest.fail("No FINAL message received from ASR")

  @pytest.mark.asyncio  
  async def test_llm_ttft():
      """LLM Time-to-First-Token must be < 200ms."""
      t0 = time.perf_counter()
      first_token_time = None
      
      async with httpx.AsyncClient(timeout=30.0) as client:
          async with client.stream("POST", LLM_HTTP, json={
              "model": "qwen3-8b", "stream": True, "max_tokens": 100,
              "messages": [{"role": "user", "content": "List 3 bullet points about binary search."}]
          }) as r:
              async for line in r.aiter_lines():
                  if line.startswith("data: ") and first_token_time is None:
                      first_token_time = (time.perf_counter() - t0) * 1000
                      break
      
      assert first_token_time < 200, f"TTFT {first_token_time:.1f}ms exceeds 200ms"
      print(f"TTFT: {first_token_time:.1f}ms")
  ```

### Full End-to-End Test

- [ ] **T4** — Create `tests/integration/test_full_pipeline.py`:

  ```python
  import pytest, asyncio, websockets, json, time
  from tests.conftest import *

  @pytest.mark.asyncio
  async def test_full_pipeline_e2e(sample_speech_bytes, sample_resume):
      """
      Full pipeline: audio → VAD → ASR → LLM → frontend WS.
      Must complete within 1000ms total (hard limit).
      """
      tokens_received = []
      pipeline_start = None

      async with websockets.connect(ORCHESTRATOR_WS) as frontend_ws:
          # Start session
          await frontend_ws.send(json.dumps({
              "type": "START_SESSION",
              "resume_id": "",
              "jd_text": "Software Engineer role requiring Python and algorithms"
          }))
          
          # Wait for STATUS confirmation
          msg = json.loads(await asyncio.wait_for(frontend_ws.recv(), timeout=5.0))
          assert msg["type"] == "STATUS"

          # Inject a known question directly via transcript (simulating ASR output)
          # This bypasses audio capture to test the reasoning pipeline only
          async with websockets.connect(f"{ORCHESTRATOR_WS.replace('/ws', '')}/debug/inject") as debug_ws:
              pipeline_start = time.perf_counter()
              await debug_ws.send(json.dumps({
                  "type": "INJECT_TRANSCRIPT",
                  "speaker": "interviewer",
                  "text": "Can you implement a two sum algorithm and explain its complexity?"
              }))

          # Collect streaming tokens
          deadline = time.perf_counter() + 2.0  # 2 second timeout
          while time.perf_counter() < deadline:
              try:
                  msg = json.loads(await asyncio.wait_for(frontend_ws.recv(), timeout=0.5))
                  if msg["type"] == "TOKEN":
                      if not tokens_received and pipeline_start:
                          ttft = (time.perf_counter() - pipeline_start) * 1000
                          print(f"End-to-end TTFT: {ttft:.1f}ms")
                          assert ttft < 1000, f"E2E latency {ttft:.1f}ms exceeds 1000ms hard limit"
                      tokens_received.append(msg["text"])
                      if msg.get("done"):
                          break
              except asyncio.TimeoutError:
                  break

          full_response = "".join(tokens_received)
          assert len(full_response) > 50, "Response too short — LLM may not have responded"
          assert "•" in full_response or "-" in full_response, "Response not formatted as bullets"
          print(f"Response ({len(full_response)} chars): {full_response[:200]}")
  ```

- [ ] **T5** — Add a `/debug/inject` endpoint to `services/orchestrator/main.py` for testing only:
  ```python
  @app.websocket("/debug/inject")
  async def debug_inject(websocket: WebSocket):
      """Test-only endpoint: injects a transcript entry and triggers LLM."""
      await websocket.accept()
      msg = json.loads(await websocket.receive_text())
      if msg["type"] == "INJECT_TRANSCRIPT":
          # Find the most recent active session
          for session in session_manager._sessions.values():
              if session.active:
                  from .pipeline import _trigger_llm
                  await _trigger_llm(session, msg["text"])
                  break
      await websocket.close()
  ```

### Stress Test

- [ ] **T6** — Create `tests/integration/test_stress.py`:
  ```python
  import asyncio, time, websockets, json
  from tests.conftest import ORCHESTRATOR_WS

  async def test_60_minute_session_simulation():
      """
      Simulate 60 minutes of questions (one every 2 minutes = 30 questions).
      Assert: no memory leak, no connection drop, latency stays consistent.
      """
      questions = [
          "Implement binary search", "Tell me about yourself",
          "Design a URL shortener", "What is a hash table?",
          # ... add 26 more
      ] * 6  # Repeat to reach 30

      latencies = []
      async with websockets.connect(ORCHESTRATOR_WS) as ws:
          await ws.send(json.dumps({"type": "START_SESSION", "jd_text": "Test role"}))
          await ws.recv()

          for q in questions[:30]:
              t0 = time.perf_counter()
              # inject question, collect first token
              # ... (similar to E2E test)
              latencies.append((time.perf_counter() - t0) * 1000)
              await asyncio.sleep(2)  # 2 second gap between questions

      avg = sum(latencies) / len(latencies)
      p95 = sorted(latencies)[int(len(latencies) * 0.95)]
      print(f"Stress test: avg={avg:.1f}ms, p95={p95:.1f}ms")
      assert p95 < 1500, f"p95 latency {p95:.1f}ms too high under load"
  ```

### Latency Report

- [ ] **T7** — Create `tests/integration/generate_report.py` that runs all latency tests and writes results to `tests/LATENCY_REPORT.md`.

- [ ] **T8** — Fill in `MODULE_STATUS.md` metrics section with actual measured values.

- [ ] **T9** — If any stage fails its latency target, document in `DECISIONS_LOG.md` with the bottleneck analysis and mitigation applied.

- [ ] **T10** — Update `MODULE_STATUS.md` marking MOD-13 DONE only when ALL latency targets are met.

---

## Acceptance Criteria

- [ ] AC1: VAD processes 30ms chunk in < 1ms (avg across 100 runs).
- [ ] AC2: ASR returns FINAL for 5-second audio in < 500ms.
- [ ] AC3: LLM Time-to-First-Token < 200ms.
- [ ] AC4: End-to-end pipeline (inject question → first token at UI) < 1000ms.
- [ ] AC5: 30-question stress test: p95 latency < 1500ms, zero WebSocket disconnects.
- [ ] AC6: `LATENCY_REPORT.md` exists with all measurements documented.

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-13 — Integration & Latency Testing
STATUS           : [DONE / BLOCKED]

LATENCY RESULTS:
- VAD: [X]ms avg
- ASR: [X]ms for 5s audio
- LLM TTFT: [X]ms
- E2E Total: [X]ms
- Stress p95: [X]ms

ALL TARGETS MET: [YES / NO — list failures if NO]

LATENCY REPORT: tests/LATENCY_REPORT.md (created)

NEXT MODULES UNLOCKED: MOD-14 (Packaging)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
You are working on GhostCopilot (Stealth AI Interview Copilot).
Your assignment is MOD-14 — Packaging & Distribution.

MOD-13 is complete. All latency targets are met.
The system is fully functional and tested.

Before starting:
1. Read: AGENT_PROTOCOL.md
2. Read: modules/MOD-14_packaging.md

Complete all tasks, meet acceptance criteria, output the final Handoff Prompt.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
