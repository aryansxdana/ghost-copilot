# MOD-06: Local LLM Inference Server (vLLM)

## Module Identity
- **ID:** MOD-06
- **Status:** NOT_STARTED
- **Dependencies:** MOD-00 (Docker available, config/models.yaml created)
- **Dependents:** MOD-08 (orchestrator sends prompts here), MOD-10 (vision model also served here), MOD-11 (prompt format built for this model)

## Mission
Deploy Qwen3-8B (or Mistral Small 3 as fallback) locally using vLLM, exposing an OpenAI-compatible API at `http://localhost:8001/v1/chat/completions` with streaming enabled.

---

## Context (Self-Contained)

### Why vLLM?
- **PagedAttention**: Treats the KV-cache like virtual memory pages. Eliminates memory fragmentation. Allows running long rolling context (resume + JD + full 60-min transcript) without OOM.
- **Continuous batching**: Starts returning tokens immediately as they're generated, not waiting for the full response.
- **OpenAI-compatible API**: Drop-in replacement for OpenAI API calls. The orchestrator uses standard `httpx` POST requests.
- **Quantization support**: fp8, AWQ, GPTQ for fitting models in consumer VRAM.

### Model Selection Logic
```
if VRAM >= 8GB:
    use Qwen3-8B (fp8 quantized, 131K context)
elif VRAM >= 6GB:
    use Mistral-Small-3 (Q4_K_M, 32K context)
else:
    use Phi-4-mini (Q4_K_M, 128K context, 4GB VRAM)
```

### Interface Contract (IC-03)
The orchestrator sends to `http://localhost:8001/v1/chat/completions`:
```json
{
  "model": "qwen3-8b",
  "stream": true,
  "max_tokens": 512,
  "temperature": 0.3,
  "messages": [
    { "role": "system", "content": "..." },
    { "role": "user", "content": "..." }
  ]
}
```
vLLM responds with SSE stream:
```
data: {"choices":[{"delta":{"content":"token"},"finish_reason":null}]}
data: [DONE]
```

---

## Files to Create

```
services/llm/
├── docker-compose.yml     ← NVIDIA GPU deployment
├── start_vllm.sh          ← Script to start vLLM with correct args
├── start_vllm.ps1         ← Windows version
├── model_selector.py      ← Detects hardware and selects model
└── README.md
```

---

## Implementation Tasks

- [ ] **T1** — Create `services/llm/model_selector.py`:
  ```python
  import subprocess, json

  def detect_vram_gb() -> float:
      try:
          out = subprocess.check_output(
              ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
              text=True
          )
          return float(out.strip()) / 1024  # MB to GB
      except:
          return 0.0  # No NVIDIA GPU

  def select_model() -> dict:
      vram = detect_vram_gb()
      if vram >= 8:
          return {"model_id": "Qwen/Qwen3-8B", "quantization": "fp8", "alias": "qwen3-8b"}
      elif vram >= 6:
          return {"model_id": "mistralai/Mistral-Small-3.1-24B-Instruct-2503",
                  "quantization": "awq", "alias": "mistral-small-3"}
      else:  # Apple Silicon or low VRAM
          return {"model_id": "microsoft/Phi-4-mini-instruct",
                  "quantization": "awq", "alias": "phi-4-mini"}

  if __name__ == "__main__":
      print(json.dumps(select_model(), indent=2))
  ```

- [ ] **T2** — Create `services/llm/start_vllm.sh`:
  ```bash
  #!/bin/bash
  MODEL=$(python3 model_selector.py | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['model_id'])")
  QUANT=$(python3 model_selector.py | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['quantization'])")
  ALIAS=$(python3 model_selector.py | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['alias'])")

  echo "Starting vLLM with model: $MODEL (quantization: $QUANT)"

  python -m vllm.entrypoints.openai.api_server \
      --model "$MODEL" \
      --served-model-name "$ALIAS" \
      --quantization "$QUANT" \
      --port 8001 \
      --host 0.0.0.0 \
      --max-model-len 32768 \
      --gpu-memory-utilization 0.90 \
      --enable-prefix-caching \
      --disable-log-requests
  ```

- [ ] **T3** — Create `services/llm/start_vllm.ps1` (Windows equivalent):
  ```powershell
  $model = python model_selector.py | ConvertFrom-Json
  python -m vllm.entrypoints.openai.api_server `
      --model $model.model_id `
      --served-model-name $model.alias `
      --quantization $model.quantization `
      --port 8001 --host 0.0.0.0 `
      --max-model-len 32768 `
      --gpu-memory-utilization 0.90 `
      --enable-prefix-caching `
      --disable-log-requests
  ```

- [ ] **T4** — Create `services/llm/docker-compose.yml` for NVIDIA GPU deployment:
  ```yaml
  version: '3.8'
  services:
    vllm:
      image: vllm/vllm-openai:latest
      command: >
        --model Qwen/Qwen3-8B
        --served-model-name qwen3-8b
        --quantization fp8
        --port 8001
        --max-model-len 32768
        --gpu-memory-utilization 0.90
        --enable-prefix-caching
      ports:
        - "8001:8001"
      volumes:
        - ~/.cache/huggingface:/root/.cache/huggingface
      environment:
        - HUGGING_FACE_HUB_TOKEN=${HUGGING_FACE_HUB_TOKEN}
      deploy:
        resources:
          reservations:
            devices:
              - driver: nvidia
                count: 1
                capabilities: [gpu]
      restart: unless-stopped
  ```

- [ ] **T5** — Update `docker/docker-compose.full.yml` to include the LLM service.

- [ ] **T6** — Create `services/llm/README.md` documenting:
  - Prerequisites: NVIDIA driver, CUDA 12.1+, 8GB+ VRAM, or Apple Silicon with MLX
  - Alternative for Apple Silicon: use `mlx-lm` instead of vLLM:
    ```bash
    pip install mlx-lm
    mlx_lm.server --model mlx-community/Qwen3-8B-4bit --port 8001
    ```
  - How to verify: `curl http://localhost:8001/v1/models`
  - Expected response time: first token < 200ms

- [ ] **T7** — Write test script `tests/llm/test_llm.py`:
  ```python
  import httpx, time, json

  def test_streaming_latency():
      start = time.perf_counter()
      first_token_time = None
      
      with httpx.stream("POST", "http://localhost:8001/v1/chat/completions",
          json={
              "model": "qwen3-8b",
              "stream": True,
              "max_tokens": 100,
              "messages": [
                  {"role": "user", "content": "List 3 bullet points about binary search."}
              ]
          }) as r:
          for line in r.iter_lines():
              if line.startswith("data: ") and first_token_time is None:
                  first_token_time = time.perf_counter() - start
                  print(f"Time to first token: {first_token_time*1000:.1f}ms")

      assert first_token_time < 0.2, f"TTFT too slow: {first_token_time*1000:.1f}ms"
      print("PASS")
  ```

- [ ] **T8** — Update `MODULE_STATUS.md`.

---

## Apple Silicon Note (No Docker Required)

For Apple Silicon users, install MLX and use:
```bash
pip install mlx-lm
mlx_lm.server --model mlx-community/Qwen3-8B-4bit --port 8001 --host 0.0.0.0
```
This serves an OpenAI-compatible API identical to vLLM. The orchestrator code is identical.

---

## Acceptance Criteria

- [ ] AC1: `curl http://localhost:8001/v1/models` returns a list containing the model alias.
- [ ] AC2: A streaming completion request returns the first token in < 200ms.
- [ ] AC3: A 512-token response streams completely in < 5 seconds.
- [ ] AC4: The service handles 3 concurrent requests without OOM (stress test in `test_llm.py`).
- [ ] AC5: After 60 minutes of continuous operation with a 32K token context, no memory leak detected (memory usage stable).

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-06 — LLM Inference Server (vLLM)
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- services/llm/ (all files)
- tests/llm/test_llm.py

MODEL SERVING: [qwen3-8b / mistral-small-3 / phi-4-mini]
TTFT MEASURED: [Xms]
PLATFORM: [NVIDIA vLLM / Apple MLX / CPU]

NEXT MODULES UNLOCKED: MOD-08, MOD-11

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Check MODULE_STATUS.md. If MOD-04, MOD-05, MOD-07 are all DONE,
proceed to MOD-08 — Central Orchestrator.

"Your assignment is MOD-08 — Central Orchestrator.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-08_orchestrator.md"
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
