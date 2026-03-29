# 📊 GhostCopilot — Latency Report
> Module: MOD-13 Integration & Latency Testing
> Generated: 2026-03-29 (initial scaffold — run generate_report.py with live services)
> Platform: All platforms

---

## Summary

| Stage | Target | Hard Limit | Measured | Result |
|-------|--------|-----------|---------|--------|
| VAD per 30ms chunk | < 1ms | 5ms | run `generate_report.py` | ⏭ PENDING |
| ASR (5s audio) | < 500ms | 1000ms | run `generate_report.py` | ⏭ PENDING |
| LLM Time-to-First-Token | < 200ms | 500ms | run `generate_report.py` | ⏭ PENDING |
| WebSocket round-trip | < 10ms | 30ms | run `generate_report.py` | ⏭ PENDING |
| **End-to-end total** | **< 500ms** | **1000ms** | run `generate_report.py` | ⏭ PENDING |

**Overall: ⏭ PENDING — run `python tests/integration/generate_report.py` with all services running**

---

## How to Generate Full Results

### 1. Start all services

```bash
# Terminal 1: Parakeet ASR
docker compose -f docker/docker-compose.asr.yml up

# Terminal 2: vLLM Inference
bash services/llm/start_vllm.sh

# Terminal 3: Orchestrator
cd services/orchestrator
uvicorn main:app --host 0.0.0.0 --port 8000

# Terminal 4: Electron app
npm run dev --workspace=apps/desktop
```

### 2. Generate fixtures (once)

```bash
python tests/fixtures/generate_fixtures.py
```

### 3. Run stage-by-stage latency tests

```bash
pytest tests/integration/test_latency_profile.py -v -s
```

### 4. Run end-to-end pipeline test

```bash
pytest tests/integration/test_full_pipeline.py -v -s
```

### 5. Run stress test (optional — takes ~5 minutes)

```bash
pytest tests/integration/test_stress.py -v -s
```

### 6. Generate this report automatically

```bash
python tests/integration/generate_report.py
```

---

## Acceptance Criteria

| Criterion | Target | Status |
|-----------|--------|--------|
| AC1: VAD avg < 1ms | avg < 1.0ms | ⏭ PENDING |
| AC2: ASR < 500ms | < 500ms | ⏭ PENDING |
| AC3: LLM TTFT < 200ms | < 200ms | ⏭ PENDING |
| AC4: E2E < 1000ms | < 1000ms | ⏭ PENDING |
| AC5: Stress p95 < 1500ms, 0 disconnects | manual stress run | ⏭ PENDING |
| AC6: This report exists | file present | ✅ PASS |

---

## Design Rationale for Targets

| Stage | Why this target |
|-------|----------------|
| VAD < 1ms | VAD runs on every 30ms audio chunk. At 1ms/chunk, VAD consumes < 3.3% of real-time audio bandwidth on a single core. Budget from MOD-04. |
| ASR < 500ms | Parakeet CTC on GPU should process 5s audio in ~30ms real time. 500ms includes model warm-up and IC-02 WebSocket overhead. |
| LLM TTFT < 200ms | vLLM on GPU with Qwen3-8B, continuous batching. TTFT dominated by prefill; target matches MOD-06 budget. |
| WS < 10ms | localhost WebSocket round-trip — pure transport overhead. Well within OS TCP stack capability. |
| E2E < 500ms | Sum: ~35ms (ASR) + ~150ms (LLM TTFT) + ~5ms (WS) = ~190ms. 500ms target gives comfortable margin for pipeline overhead and scheduler jitter. |

---

## Notes

- This file is scaffolded at module creation time. Run `generate_report.py` to populate with real measurements.
- AC5 (stress test) results are appended to this file after running `test_stress.py`.
- All latency measurements assume GPU hardware (NVIDIA A10 or better for LLM; GPU not required for VAD).

---

*Scaffold created by MOD-13 Agent-13 on 2026-03-29*
*Full results populated by: `python tests/integration/generate_report.py`*
