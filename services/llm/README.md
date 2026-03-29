# LLM Inference Server (MOD-06)

Local Qwen3-8B (or fallback) served via vLLM at `http://localhost:8001/v1`.
OpenAI-compatible API — the orchestrator uses it exactly like the OpenAI API.

---

## Prerequisites

| Path | Requirement |
|------|------------|
| NVIDIA (≥ 8GB VRAM) | CUDA 12.1+, `pip install vllm` |
| Apple Silicon | `pip install mlx-lm` |
| CPU fallback | `pip install vllm` (slow — not recommended for production) |

---

## Quick Start

### Step 1 — Detect your hardware
```bash
python services/llm/model_selector.py --check
```

### Step 2 — Start the server

**NVIDIA GPU (Linux / Windows WSL):**
```bash
bash services/llm/start_vllm.sh
```

**NVIDIA GPU (Windows PowerShell):**
```powershell
.\services\llm\start_vllm.ps1
```

**NVIDIA GPU (Docker — recommended for isolation):**
```bash
cd services/llm
docker compose up -d
```

**Apple Silicon (macOS):**
```bash
pip install mlx-lm
mlx_lm.server --model mlx-community/Qwen3-8B-4bit --port 8001 --host 0.0.0.0
```

---

## Verify

```bash
curl http://localhost:8001/v1/models
```
Expected: JSON list containing the model alias (`qwen3-8b`, `mistral-small-3`, or `phi-4-mini`).

```bash
curl http://localhost:8001/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"qwen3-8b","stream":false,"max_tokens":50,"messages":[{"role":"user","content":"Hi"}]}'
```

---

## Model Selection Logic

| VRAM | Model | Quantization | Expected TTFT |
|------|-------|-------------|--------------|
| ≥ 8 GB (NVIDIA) | Qwen3-8B | fp8 | < 100ms |
| ≥ 6 GB (NVIDIA) | Mistral-Small-3 | AWQ | < 150ms |
| ≥ 4 GB (NVIDIA) | Phi-4-mini | AWQ | < 200ms |
| Apple Silicon | Qwen3-8B-4bit | MLX 4-bit | < 200ms |

Target from INTERFACES.md: **TTFT < 200ms** (IC-03)

---

## BYOK Cloud Fallback (GAP-04)

If no GPU is available, set `OPENAI_API_KEY` in `config/.env`.
The orchestrator checks for this key and routes LLM calls to OpenAI/Anthropic
when the local server is unavailable.

```env
OPENAI_API_KEY=sk-...
```

---

## Interface (IC-03)

`POST http://localhost:8001/v1/chat/completions`

```json
{
  "model": "qwen3-8b",
  "stream": true,
  "max_tokens": 512,
  "temperature": 0.3,
  "messages": [
    { "role": "system", "content": "..." },
    { "role": "user",   "content": "..." }
  ]
}
```

SSE stream response → `data: {"choices":[{"delta":{"content":"token"}}]}`
