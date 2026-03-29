"""
MOD-06 acceptance criteria tests — LLM Inference Server.

Requires vLLM (or mlx_lm.server) running on http://localhost:8001.

Run:
    python tests/llm/test_llm.py
    pytest tests/llm/test_llm.py -v
"""

import json
import sys
import time
import threading
from pathlib import Path

try:
    import httpx
except ImportError:
    print("ERROR: httpx not installed. Run: pip install httpx")
    sys.exit(1)

BASE = "http://localhost:8001"
TIMEOUT = 30.0


def _model_alias() -> str:
    """Detect the running model alias from /v1/models."""
    try:
        r = httpx.get(f"{BASE}/v1/models", timeout=5)
        data = r.json()
        return data["data"][0]["id"]
    except Exception:
        return "qwen3-8b"  # default


def _chat(messages: list[dict], stream: bool = True, max_tokens: int = 100) -> dict:
    """Helper: POST to chat/completions, return parsed body or None."""
    alias = _model_alias()
    payload = {
        "model": alias,
        "stream": stream,
        "max_tokens": max_tokens,
        "temperature": 0.3,
        "messages": messages,
    }
    r = httpx.post(f"{BASE}/v1/chat/completions", json=payload, timeout=TIMEOUT)
    r.raise_for_status()
    return r


# ── AC1: /v1/models returns the model alias ───────────────────────────────────

def test_ac1_models_endpoint():
    """AC1: GET /v1/models returns a list containing the serving alias."""
    try:
        r = httpx.get(f"{BASE}/v1/models", timeout=5)
    except Exception as exc:
        print(f"  ERROR: Cannot reach {BASE} — is the server running? ({exc})")
        return False

    assert r.status_code == 200, f"HTTP {r.status_code}"
    data = r.json()
    assert "data" in data and len(data["data"]) > 0, "No models returned"
    alias = data["data"][0]["id"]
    print(f"  AC1: PASS — serving model: {alias}")
    return True


# ── AC2: First token arrives in < 200ms ───────────────────────────────────────

def test_ac2_streaming_ttft():
    """AC2: Time-to-first-token < 200ms for a short prompt."""
    alias = _model_alias()
    payload = {
        "model": alias,
        "stream": True,
        "max_tokens": 50,
        "messages": [{"role": "user", "content": "Reply with one word: hello"}],
    }

    first_token_ms = None
    t0 = time.perf_counter()

    try:
        with httpx.stream("POST", f"{BASE}/v1/chat/completions",
                          json=payload, timeout=TIMEOUT) as resp:
            for line in resp.iter_lines():
                if line.startswith("data: ") and first_token_ms is None:
                    chunk = line[6:]
                    if chunk == "[DONE]":
                        break
                    try:
                        obj = json.loads(chunk)
                        delta = obj["choices"][0]["delta"].get("content", "")
                        if delta:
                            first_token_ms = (time.perf_counter() - t0) * 1000
                            break
                    except Exception:
                        pass
    except Exception as exc:
        print(f"  ERROR: {exc}")
        return False

    if first_token_ms is None:
        print("  FAIL: No token received")
        return False

    print(f"  AC2: TTFT = {first_token_ms:.1f}ms (target < 200ms)")
    assert first_token_ms < 200, f"TTFT too slow: {first_token_ms:.1f}ms"
    print("  AC2: PASS")
    return True


# ── AC3: 512-token response completes in < 5s ─────────────────────────────────

def test_ac3_full_response_time():
    """AC3: A 512-token streaming response completes in < 5 seconds."""
    alias = _model_alias()
    payload = {
        "model": alias,
        "stream": True,
        "max_tokens": 512,
        "messages": [
            {"role": "user",
             "content": "Write a detailed technical explanation of how quicksort works."}
        ],
    }

    t0 = time.perf_counter()
    total_tokens = 0

    try:
        with httpx.stream("POST", f"{BASE}/v1/chat/completions",
                          json=payload, timeout=30) as resp:
            for line in resp.iter_lines():
                if line.startswith("data: "):
                    chunk = line[6:]
                    if chunk == "[DONE]":
                        break
                    try:
                        obj = json.loads(chunk)
                        delta = obj["choices"][0]["delta"].get("content", "")
                        if delta:
                            total_tokens += 1
                    except Exception:
                        pass
    except Exception as exc:
        print(f"  ERROR: {exc}")
        return False

    elapsed = time.perf_counter() - t0
    print(f"  AC3: {total_tokens} tokens in {elapsed:.2f}s (target < 5s)")
    assert elapsed < 5.0, f"Response took too long: {elapsed:.2f}s"
    print("  AC3: PASS")
    return True


# ── AC4: 3 concurrent requests without OOM ───────────────────────────────────

def test_ac4_concurrent_requests():
    """AC4: 3 concurrent chat requests all complete successfully."""
    alias = _model_alias()
    results = []
    errors = []

    def _make_request(idx: int):
        try:
            payload = {
                "model": alias,
                "stream": False,
                "max_tokens": 50,
                "messages": [{"role": "user", "content": f"Say 'OK {idx}'"}],
            }
            r = httpx.post(f"{BASE}/v1/chat/completions", json=payload, timeout=TIMEOUT)
            r.raise_for_status()
            results.append(idx)
        except Exception as exc:
            errors.append(f"Request {idx}: {exc}")

    threads = [threading.Thread(target=_make_request, args=(i,)) for i in range(3)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = (time.perf_counter() - t0) * 1000

    print(f"  AC4: {len(results)}/3 requests succeeded in {elapsed:.0f}ms")
    if errors:
        print(f"  AC4: Errors: {errors}")
    assert len(results) == 3, f"Only {len(results)}/3 requests succeeded"
    print("  AC4: PASS")
    return True


# ── Runner ─────────────────────────────────────────────────────────────────────

def run_all():
    tests = [
        ("AC1 — /v1/models endpoint",       test_ac1_models_endpoint),
        ("AC2 — Streaming TTFT < 200ms",    test_ac2_streaming_ttft),
        ("AC3 — 512-token response < 5s",   test_ac3_full_response_time),
        ("AC4 — 3 concurrent requests",     test_ac4_concurrent_requests),
    ]

    passed = failed = 0
    for name, fn in tests:
        print(f"\n[{name}]")
        try:
            ok = fn()
            if ok:
                passed += 1
            else:
                failed += 1
        except AssertionError as e:
            print(f"  FAIL: {e}")
            failed += 1
        except Exception as e:
            print(f"  ERROR: {e}")
            failed += 1

    print(f"\n{'=' * 50}")
    print(f"Results: {passed} passed, {failed} failed")
    print("NOTE: AC5 (60-min memory stability) requires manual monitoring.")
    return failed == 0


if __name__ == "__main__":
    ok = run_all()
    sys.exit(0 if ok else 1)
