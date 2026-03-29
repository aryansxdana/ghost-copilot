# Vision Service — MOD-10

FastAPI wrapper that exposes a local multimodal LLM (Qwen2-VL or LLaVA via vLLM)
as a simple screenshot-analysis endpoint for GhostCopilot.

---

## Endpoint

`POST http://localhost:9001/analyze`

```json
// Request
{ "image_b64": "<base64-encoded PNG>", "task": "extract_code" }

// Response
{
  "extracted_code": "def twoSum(nums, target):\n    ...",
  "problem_description": "Given an array of integers, return indices of two numbers that add up to target.",
  "language": "python",
  "errors_detected": []
}
```

`GET http://localhost:9001/health` → `{"status": "ok"}`

---

## Setup

### Requirements

```bash
pip install -r requirements.txt
```

### Running

```bash
python server.py
# or
uvicorn server:app --host 0.0.0.0 --port 9001
```

---

## Vision Model Requirements

The service forwards images to the **existing vLLM instance** (MOD-06, port 8001).
The vision model must be loaded separately from the text LLM.

### VRAM Requirements

| Configuration | VRAM Needed |
|---|---|
| Qwen3-8B (text) only | ~10 GB |
| Qwen2-VL-7B (vision) only | ~10 GB |
| Both simultaneously | ~20 GB |
| Phi-4-mini (text) + LLaVA-Phi3 (vision) | ~12 GB |

**If you have < 16 GB VRAM:** Use vision mode only when needed — the UI toggle
(Coding Mode) unloads the text model and loads the vision model on demand.
See `config/models.yaml` for the model selector configuration (MOD-06).

### Loading the Vision Model

```bash
# Start vLLM with the vision model (instead of / in addition to the text LLM)
python -m vllm.entrypoints.openai.api_server \
  --model Qwen/Qwen2-VL-7B-Instruct \
  --port 8001 \
  --served-model-name qwen2-vl-7b
```

Or use the model selector from MOD-06:
```bash
VISION_ENABLED=true python services/llm/model_selector.py
```

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `VLLM_URL` | `http://localhost:8001/v1/chat/completions` | vLLM endpoint |
| `VISION_MODEL` | `qwen2-vl-7b` | Model alias (must match `--served-model-name`) |
| `VISION_PORT` | `9001` | Port this service listens on |

---

## Privacy

**All processing is strictly localhost.** No image data is transmitted outside
the machine. The screenshot is base64-encoded in memory, sent to the local
vLLM process over loopback (127.0.0.1), and discarded after analysis.

---

## Graceful Degradation (AC5)

If the vision model is not loaded or vLLM is unreachable, the `/analyze`
endpoint returns a degraded response with all null fields rather than an
HTTP error. The orchestrator detects this and continues without vision context:

```json
{
  "extracted_code": null,
  "problem_description": null,
  "language": null,
  "errors_detected": [],
  "error": "vision_model_unavailable"
}
```

---

## macOS Screen Recording Permission

On macOS, the Electron app must have Screen Recording permission granted:

> **System Preferences → Privacy & Security → Screen Recording → enable GhostCopilot**

Without this permission, `desktopCapturer` returns a blank black frame.
The screen capturer (`screen-capturer.ts`) detects blank frames by checking
the compressed PNG size and logs a warning rather than sending useless data
to the vision service.
