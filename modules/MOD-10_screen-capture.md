# MOD-10: Screen Capture & Vision Integration

## Module Identity
- **ID:** MOD-10
- **Status:** NOT_STARTED
- **Dependencies:** MOD-01 (Electron desktopCapturer API), MOD-06 (LLM server — vision model served here), MOD-08 (orchestrator receives vision output)
- **Dependents:** MOD-13 (integration testing)

## Mission
Implement the "Coding Copilot" feature: periodically capture a region of the screen containing the code editor, extract the code and problem statement using a local vision model, and feed this as additional context to the LLM reasoning pipeline.

---

## Context (Self-Contained)

### The Problem It Solves
In a locked-down technical assessment (LeetCode, HackerRank, CoderPad), the candidate cannot copy/paste code. The Electron app captures the screen silently, sends the image to a local vision model, which reads and understands the code, problem description, and any visible error messages.

### Architecture
```
Electron Main Process
    │ desktopCapturer.getSources() every 3 seconds
    │ Captures bounded region as PNG
    │
    ▼
Vision Service (localhost:9001)
    │ Qwen-VL or LLaVA running in vLLM (same instance as MOD-06)
    │ Extracts: code text, problem description, language, errors
    │
    ▼
Orchestrator
    │ Receives JSON from vision service
    │ Injects into LLM context: "Candidate is currently coding: [code]"
```

### Interface Contract (IC-05)
POST `http://localhost:9001/analyze`:
```json
Request:  { "image_b64": "base64-PNG", "task": "extract_code" }
Response: { "extracted_code": "...", "problem_description": "...", "language": "python", "errors_detected": [] }
```

### Vision Model
Use `Qwen/Qwen2-VL-7B-Instruct` (or `llava-v1.6-mistral-7b`) served through the existing vLLM instance (MOD-06 port 8001). The vision service at port 9001 is a lightweight FastAPI wrapper that prepares the image for the multimodal LLM.

---

## Files to Create

```
apps/desktop/src/main/
└── screen-capturer.ts         ← Electron screen capture logic

services/vision/
├── server.py                  ← FastAPI vision service (port 9001)
├── requirements.txt
└── README.md

services/orchestrator/
└── vision_client.py           ← HTTP client to call vision service
```

---

## Implementation Tasks

### Electron Screen Capturer

- [ ] **T1** — Create `apps/desktop/src/main/screen-capturer.ts`:
  ```typescript
  import { desktopCapturer, screen, nativeImage } from 'electron'

  export interface CaptureRegion {
    x: number; y: number; width: number; height: number
  }

  export async function captureScreenRegion(region?: CaptureRegion): Promise<string> {
    /**
     * Captures the primary display and returns base64 PNG.
     * If region is provided, crops to that region.
     */
    const primaryDisplay = screen.getPrimaryDisplay()
    const { width, height } = primaryDisplay.size

    const sources = await desktopCapturer.getSources({
      types: ['screen'],
      thumbnailSize: { width, height }
    })

    const primarySource = sources[0]
    if (!primarySource) throw new Error('No screen source found')

    let img = primarySource.thumbnail
    
    if (region) {
      img = img.crop(region)
    }

    return img.toDataURL().split(',')[1]  // Return base64 part only
  }

  export function startPeriodicCapture(
    intervalMs: number,
    region: CaptureRegion | undefined,
    onCapture: (base64Png: string) => void
  ): () => void {
    const id = setInterval(async () => {
      try {
        const b64 = await captureScreenRegion(region)
        onCapture(b64)
      } catch (e) {
        console.warn('[ScreenCapturer]', e)
      }
    }, intervalMs)
    return () => clearInterval(id)
  }
  ```

- [ ] **T2** — Add IPC handlers for screen capture in `apps/desktop/src/main/ipc-handlers.ts`:
  ```typescript
  ipcMain.handle('vision:start-capture', (_, region) => {
    stopCapture = startPeriodicCapture(3000, region, async (b64) => {
      // POST to vision service
      await fetch('http://localhost:9001/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ image_b64: b64, task: 'extract_code' })
      }).then(r => r.json()).then(result => {
        // Forward to orchestrator via WebSocket
        mainWindow.webContents.send('vision:result', result)
      })
    })
  })
  ipcMain.handle('vision:stop-capture', () => stopCapture?.())
  ```

- [ ] **T3** — Add "Coding Mode" toggle to `apps/desktop/src/renderer/components/ControlBar.tsx` (handled by MOD-02 agent, but document the IPC call here): calls `window.ghostAPI.startVisionCapture(region)`.

### Vision Service

- [ ] **T4** — Create `services/vision/requirements.txt`:
  ```
  fastapi>=0.111.0
  uvicorn[standard]
  httpx>=0.27.0
  Pillow>=10.0.0
  base64
  ```

- [ ] **T5** — Create `services/vision/server.py`:
  ```python
  import base64, httpx, json
  from fastapi import FastAPI
  from pydantic import BaseModel
  from PIL import Image
  import io

  app = FastAPI(title="GhostCopilot Vision Service")

  VLLM_URL = "http://localhost:8001/v1/chat/completions"
  VISION_MODEL = "qwen2-vl-7b"  # Must be loaded in vLLM

  class AnalyzeRequest(BaseModel):
      image_b64: str
      task: str = "extract_code"

  PROMPTS = {
      "extract_code": """Look at this screenshot. Extract:
  1. The complete code visible (if any)
  2. The problem description or task title
  3. The programming language
  4. Any visible error messages

  Respond ONLY with JSON in this exact format:
  {"extracted_code": "...", "problem_description": "...", "language": "...", "errors_detected": [...]}
  If any field is not visible, use null.""",
      "describe_problem": "Describe the coding problem shown in this screenshot in 2 sentences."
  }

  @app.post("/analyze")
  async def analyze(req: AnalyzeRequest):
      prompt = PROMPTS.get(req.task, PROMPTS["extract_code"])
      
      async with httpx.AsyncClient(timeout=15.0) as client:
          response = await client.post(VLLM_URL, json={
              "model": VISION_MODEL,
              "max_tokens": 512,
              "messages": [{
                  "role": "user",
                  "content": [
                      {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{req.image_b64}"}},
                      {"type": "text", "text": prompt}
                  ]
              }]
          })
          result = response.json()
          text = result["choices"][0]["message"]["content"]
          
          # Parse JSON from model output
          try:
              # Find JSON block in response
              start = text.find('{')
              end = text.rfind('}') + 1
              return json.loads(text[start:end])
          except Exception:
              return {"extracted_code": None, "problem_description": text, "language": None, "errors_detected": []}

  @app.get("/health")
  def health():
      return {"status": "ok"}

  if __name__ == "__main__":
      import uvicorn
      uvicorn.run(app, host="0.0.0.0", port=9001)
  ```

### Orchestrator Integration

- [ ] **T6** — Create `services/orchestrator/vision_client.py`:
  ```python
  import httpx

  VISION_URL = "http://localhost:9001/analyze"

  async def analyze_screen(image_b64: str) -> dict:
      """Calls vision service and returns extracted code/problem."""
      try:
          async with httpx.AsyncClient(timeout=10.0) as client:
              resp = await client.post(VISION_URL, json={
                  "image_b64": image_b64,
                  "task": "extract_code"
              })
              return resp.json()
      except Exception as e:
          return {"extracted_code": None, "problem_description": None, "error": str(e)}

  def format_vision_context(vision_result: dict) -> str:
      """Formats vision output for injection into LLM prompt."""
      parts = []
      if vision_result.get("problem_description"):
          parts.append(f"PROBLEM: {vision_result['problem_description']}")
      if vision_result.get("language"):
          parts.append(f"LANGUAGE: {vision_result['language']}")
      if vision_result.get("extracted_code"):
          lang = vision_result.get("language", "")
          parts.append(f"CURRENT CODE:\n```{lang}\n{vision_result['extracted_code']}\n```")
      if vision_result.get("errors_detected"):
          parts.append(f"ERRORS: {', '.join(vision_result['errors_detected'])}")
      return "\n".join(parts)
  ```

- [ ] **T7** — Integrate vision context into `services/orchestrator/pipeline.py`'s `_trigger_llm()` function:
  - Accept optional `vision_context: str` parameter
  - If provided, prepend it to the user message before the transcript

- [ ] **T8** — Write `tests/vision/test_vision.py`:
  - Opens a test PNG (a screenshot of LeetCode-style problem) from `tests/fixtures/`
  - POSTs it to the vision service
  - Asserts response contains non-null `extracted_code` or `problem_description`

- [ ] **T9** — Create a test fixture: `tests/fixtures/sample_coding_screen.png` (a simple screenshot with a code snippet and problem text).

- [ ] **T10** — Update `MODULE_STATUS.md`.

---

## Important Notes

### Screen Recording Permission (macOS)
The Electron app must request Screen Recording permission (`NSScreenCaptureUsageDescription` in `Info.plist`). Without it, `desktopCapturer` returns blank images. Handle this gracefully: detect blank/black captures, prompt user to grant permission.

### Vision Model Loading
The `qwen2-vl-7b` model is a separate model from the text LLM. If VRAM is limited (< 16GB), don't load both simultaneously. Instead, document that vision mode requires either: (a) 16GB+ VRAM, or (b) unloading the text LLM first and using a smaller vision model like `llava-phi-3`.

### Privacy
Screen captures are **never sent outside localhost**. Document this prominently in the UI.

---

## Acceptance Criteria

- [ ] AC1: `captureScreenRegion()` returns a valid base64 PNG string (not empty).
- [ ] AC2: Vision service responds to `/analyze` with a valid JSON in < 10 seconds.
- [ ] AC3: Given a screenshot of a coding problem, `extracted_code` is non-null and contains code-like text.
- [ ] AC4: Periodic capture runs every 3 seconds without memory leaks (heap stable after 5 minutes).
- [ ] AC5: If the vision service is down, the orchestrator logs a warning and continues without vision context (graceful degradation).

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-10 — Screen Capture & Vision Integration
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- apps/desktop/src/main/screen-capturer.ts
- services/vision/server.py
- services/orchestrator/vision_client.py
- tests/vision/test_vision.py

VISION LATENCY: [Xs for code extraction]
GRACEFUL DEGRADATION: [PASS/FAIL]

NEXT MODULES UNLOCKED: MOD-13 (Integration Testing)
(MOD-13 can start once MOD-10, MOD-11, MOD-12 are all DONE)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Check MODULE_STATUS.md.
Once MOD-10, MOD-11, and MOD-12 are all DONE, proceed to MOD-13.

"Your assignment is MOD-13 — Integration & Latency Testing.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-13_testing.md"
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
