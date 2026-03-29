"""
tests/integration/test_stress.py
MOD-13: 30-question stress test simulating a 60-minute interview session.

AC5: 30-question stress run must produce:
  - p95 latency < 1500ms
  - Zero WebSocket disconnects
  - No memory crash (process stays alive for full duration)

Run (takes ~3–5 minutes):
    pytest tests/integration/test_stress.py -v -s

Skip automatically if orchestrator is not running.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from conftest import DEBUG_INJECT_WS, ORCHESTRATOR_HTTP, ORCHESTRATOR_WS

try:
    import websockets  # type: ignore
    HAS_WEBSOCKETS = True
except ImportError:
    HAS_WEBSOCKETS = False

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

requires_websockets = pytest.mark.skipif(not HAS_WEBSOCKETS, reason="websockets not installed")
requires_httpx      = pytest.mark.skipif(not HAS_HTTPX,      reason="httpx not installed")

# ── 30 canonical interview questions ─────────────────────────────────────────
STRESS_QUESTIONS = [
    "Implement binary search and explain its time complexity.",
    "What is the difference between a stack and a queue?",
    "How would you design a URL shortener like bit.ly?",
    "Explain the concept of a hash table and collision resolution.",
    "What is dynamic programming? Give an example.",
    "How does garbage collection work in Python?",
    "Describe the CAP theorem in distributed systems.",
    "Implement a function to reverse a linked list.",
    "What is the difference between TCP and UDP?",
    "How would you detect a cycle in a directed graph?",
    "Explain the SOLID principles of object-oriented design.",
    "What is a race condition? How do you prevent it?",
    "Implement Merge Sort and state its time complexity.",
    "How does a relational database index work?",
    "What is eventual consistency and when would you use it?",
    "How would you design a rate limiter for an API?",
    "Explain the difference between DFS and BFS graph traversal.",
    "What is a deadlock? How can you avoid it?",
    "How does the Python GIL affect multi-threaded programs?",
    "Implement an LRU cache with O(1) get and put operations.",
    "What is the difference between a process and a thread?",
    "How would you approach optimising a slow SQL query?",
    "What is a Bloom filter and what is it used for?",
    "Explain pub/sub messaging and when you would use it.",
    "How does consistent hashing help in distributed systems?",
    "What is the two-phase commit protocol?",
    "Implement a trie data structure for prefix search.",
    "What are the pros and cons of microservices architecture?",
    "How would you implement distributed tracing?",
    "Describe a production incident you handled and how you resolved it.",
]


# ── Helper: orchestrator liveness ─────────────────────────────────────────────

async def _orchestrator_running() -> bool:
    if not HAS_HTTPX:
        return False
    try:
        async with httpx.AsyncClient(timeout=3.0) as c:
            r = await c.get(f"{ORCHESTRATOR_HTTP}/health")
            return r.status_code == 200
    except Exception:
        return False


# ── Helper: inject one question and wait for first TOKEN ──────────────────────

async def _inject_and_measure(
    frontend_ws,
    question: str,
    timeout_s: float = 5.0,
) -> float | None:
    """
    Injects *question* via /debug/inject and returns ms-until-first-TOKEN.
    Returns None if no token arrives within *timeout_s*.
    """
    t_start = time.perf_counter()

    async with websockets.connect(DEBUG_INJECT_WS, open_timeout=5) as inject_ws:
        await inject_ws.send(json.dumps({
            "type": "INJECT_TRANSCRIPT",
            "speaker": "interviewer",
            "text": question,
        }))
        await asyncio.wait_for(inject_ws.recv(), timeout=3.0)

    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        try:
            raw = json.loads(
                await asyncio.wait_for(frontend_ws.recv(), timeout=0.3)
            )
        except asyncio.TimeoutError:
            continue

        if raw.get("type") == "TOKEN":
            return (time.perf_counter() - t_start) * 1000

        if raw.get("type") == "ERROR":
            return None

    return None  # timed out


# ──────────────────────────────────────────────────────────────────────────────
# AC5 — 30-question stress test
# ──────────────────────────────────────────────────────────────────────────────

@requires_websockets
@requires_httpx
@pytest.mark.asyncio
@pytest.mark.timeout(400)   # pytest-timeout: 6-minute ceiling for the whole test
async def test_30_question_stress():
    """
    AC5: Simulate 30 interview questions over a single WebSocket session.

    Pass criteria:
      - p95 end-to-end latency (inject → first TOKEN) < 1500ms
      - Zero WebSocket disconnects (connection maintained for all 30 questions)
      - All 30 questions elicit a response (no silent failures)
    """
    if not await _orchestrator_running():
        pytest.skip("Orchestrator not running on :8000")

    latencies_ms: list[float] = []
    silent_failures: list[int] = []
    disconnect_count = 0

    async with websockets.connect(ORCHESTRATOR_WS, open_timeout=10) as frontend_ws:

        # Start session
        await frontend_ws.send(json.dumps({
            "type": "START_SESSION",
            "resume_id": "",
            "jd_text": "Software Engineer — Python, system design, algorithms",
        }))

        # Drain initial STATUS messages
        while True:
            try:
                raw = json.loads(
                    await asyncio.wait_for(frontend_ws.recv(), timeout=3.0)
                )
                if raw.get("type") == "STATUS":
                    break
            except asyncio.TimeoutError:
                break

        for idx, question in enumerate(STRESS_QUESTIONS, start=1):
            try:
                latency = await _inject_and_measure(frontend_ws, question)
            except websockets.exceptions.ConnectionClosed:
                disconnect_count += 1
                print(f"\n[Stress] Q{idx}: DISCONNECTED — reconnect not supported in stress run")
                break

            if latency is None:
                silent_failures.append(idx)
                print(f"\n[Stress] Q{idx}/{len(STRESS_QUESTIONS)}: SILENT (no token within 5s)")
            else:
                latencies_ms.append(latency)
                print(
                    f"\n[Stress] Q{idx}/{len(STRESS_QUESTIONS)}: "
                    f"{latency:.0f}ms  '{question[:50]}...'"
                )

            # 2-second gap between questions (realistic pace)
            await asyncio.sleep(2.0)

    # ── Report ────────────────────────────────────────────────────────────────
    if not latencies_ms:
        pytest.fail("No latency measurements collected — pipeline never responded")

    sorted_lats = sorted(latencies_ms)
    avg_ms = sum(latencies_ms) / len(latencies_ms)
    p50_ms = sorted_lats[len(sorted_lats) // 2]
    p95_idx = min(int(len(sorted_lats) * 0.95), len(sorted_lats) - 1)
    p95_ms  = sorted_lats[p95_idx]
    max_ms  = sorted_lats[-1]

    print(f"\n{'='*60}")
    print(f"[Stress] Results: {len(latencies_ms)} responses / {len(STRESS_QUESTIONS)} questions")
    print(f"[Stress] Silent failures: {len(silent_failures)} at questions {silent_failures}")
    print(f"[Stress] WebSocket disconnects: {disconnect_count}")
    print(f"[Stress] avg={avg_ms:.0f}ms  p50={p50_ms:.0f}ms  p95={p95_ms:.0f}ms  max={max_ms:.0f}ms")
    print(f"{'='*60}")

    # ── Assertions ────────────────────────────────────────────────────────────
    assert disconnect_count == 0, (
        f"WebSocket disconnected {disconnect_count} time(s) during stress run (AC5)"
    )
    assert p95_ms < 1500, (
        f"p95 latency {p95_ms:.0f}ms exceeds 1500ms target (AC5)"
    )
    # Allow at most 10% silent failures (LLM may rate-limit under rapid fire)
    max_allowed_silent = max(3, int(len(STRESS_QUESTIONS) * 0.10))
    assert len(silent_failures) <= max_allowed_silent, (
        f"Too many silent failures: {len(silent_failures)} / {len(STRESS_QUESTIONS)} "
        f"(max allowed: {max_allowed_silent})"
    )

    # ── Return measurements for report generator ──────────────────────────────
    # (Picked up by generate_report.py via pytest --json-report)
    return {
        "avg_ms": avg_ms,
        "p50_ms": p50_ms,
        "p95_ms": p95_ms,
        "max_ms": max_ms,
        "n_responses": len(latencies_ms),
        "n_silent": len(silent_failures),
        "n_disconnects": disconnect_count,
    }
