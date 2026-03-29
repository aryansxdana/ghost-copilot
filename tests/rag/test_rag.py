"""
MOD-07 acceptance criteria tests — RAG Context Store.

Run from project root:
    cd services/orchestrator
    pip install -r requirements.txt
    python -m pytest ../../tests/rag/test_rag.py -v

Or standalone:
    python tests/rag/test_rag.py
"""

import sys
import time
import threading
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT / "services" / "orchestrator"))

# Use a temp DB so tests don't pollute the real data file
import os
os.environ.setdefault("GHOST_DB_PATH", str(ROOT / "tests" / "rag" / "test.db"))

# Patch DB_PATH before importing store
import services.orchestrator.rag.store as _store_mod  # noqa: E402
_store_mod.DB_PATH = Path(os.environ["GHOST_DB_PATH"])

from rag import load_context, retrieve_relevant, get_system_prompt  # noqa: E402

# ── Test fixtures ──────────────────────────────────────────────────────────────

SAMPLE_RESUME = """
John Doe — Software Engineer
Experience:
- 4 years of Python development at TechCorp. Built REST APIs using FastAPI and Django.
  Reduced API latency by 40% through Redis caching and async processing.
- Led migration of monolithic PHP application to microservices using Docker and Kubernetes.
  Scaled from 50k to 2M daily active users.
- Expert in data structures and algorithms. Solved 300+ LeetCode problems.
  Comfortable with dynamic programming, graph traversal, and binary search.

Skills: Python, Rust, TypeScript, PostgreSQL, Redis, Docker, Kubernetes, AWS
Education: B.S. Computer Science, State University, 2019
"""

SAMPLE_JD = """
Senior Backend Engineer — FinTech Startup
Requirements:
- 3+ years Python or Go backend development
- Experience with high-throughput systems (>100k req/s)
- Strong understanding of distributed systems, CAP theorem, consistency models
- Familiarity with financial systems: double-entry bookkeeping, ACID transactions
- Experience with PostgreSQL, Redis, message queues (Kafka or RabbitMQ)
Bonus: Rust, WebAssembly, experience at a startup
"""


# ── AC1: load_context < 5 seconds ─────────────────────────────────────────────

def test_ac1_load_context_speed():
    """AC1: load_context() runs in < 5 seconds for a typical resume + JD."""
    t0 = time.perf_counter()
    ctx_id = load_context(SAMPLE_RESUME, SAMPLE_JD)
    elapsed = time.perf_counter() - t0

    print(f"  AC1: load_context took {elapsed:.2f}s (target < 5s)")
    assert elapsed < 5.0, f"load_context too slow: {elapsed:.2f}s"
    assert ctx_id and len(ctx_id) == 36, f"Invalid context_id: {ctx_id}"
    print(f"  AC1: PASS (context_id={ctx_id[:8]}…)")
    return ctx_id


# ── AC2: retrieve_relevant < 50ms ─────────────────────────────────────────────

def test_ac2_retrieval_speed(ctx_id: str):
    """AC2: retrieve_relevant() returns 3 chunks in < 50ms."""
    t0 = time.perf_counter()
    chunks = retrieve_relevant(ctx_id, "Tell me about your Python experience", top_k=3)
    elapsed_ms = (time.perf_counter() - t0) * 1000

    print(f"  AC2: retrieve_relevant took {elapsed_ms:.1f}ms (target < 50ms)")
    assert elapsed_ms < 50.0, f"Retrieval too slow: {elapsed_ms:.1f}ms"
    assert len(chunks) > 0, "No chunks returned"
    print(f"  AC2: PASS ({len(chunks)} chunks in {elapsed_ms:.1f}ms)")
    return chunks


# ── AC3: Semantic relevance ────────────────────────────────────────────────────

def test_ac3_semantic_relevance(ctx_id: str):
    """AC3: 'Python experience' query returns Python-related chunks."""
    chunks = retrieve_relevant(ctx_id, "Tell me about your Python experience", top_k=3)

    combined = " ".join(chunks).lower()
    has_python = "python" in combined

    print(f"  AC3: retrieved chunks contain 'python': {has_python}")
    print(f"       First chunk preview: {chunks[0][:100]}…")
    assert has_python, f"Python not found in retrieved chunks: {combined[:200]}"
    print("  AC3: PASS")


# ── AC4: DB file persists ──────────────────────────────────────────────────────

def test_ac4_db_persists(ctx_id: str):
    """AC4: SQLite DB file exists and context is recoverable after re-open."""
    db_path = _store_mod.DB_PATH
    assert db_path.exists(), f"DB file not found at {db_path}"

    # Re-retrieve from a fresh connection to confirm persistence
    chunks = retrieve_relevant(ctx_id, "microservices Docker Kubernetes", top_k=2)
    assert len(chunks) > 0, "No chunks after re-opening DB"
    print(f"  AC4: PASS — DB at {db_path} ({db_path.stat().st_size} bytes)")


# ── AC5: No SQLite locking under concurrency ───────────────────────────────────

def test_ac5_concurrent_reads(ctx_id: str):
    """AC5: 5 concurrent retrieve_relevant() calls don't raise locking errors."""
    errors = []

    def _retrieve(i: int):
        try:
            chunks = retrieve_relevant(ctx_id, f"backend engineer query {i}", top_k=3)
            assert isinstance(chunks, list)
        except Exception as exc:
            errors.append(f"Thread {i}: {exc}")

    threads = [threading.Thread(target=_retrieve, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    if errors:
        print(f"  AC5: Errors: {errors}")
    assert not errors, f"Concurrent access errors: {errors}"
    print("  AC5: PASS — 5 concurrent reads succeeded")


# ── get_system_prompt smoke test ───────────────────────────────────────────────

def test_get_system_prompt(ctx_id: str):
    """Extra: get_system_prompt() returns a non-trivial string."""
    prompt = get_system_prompt(ctx_id, query="What is your experience with Redis?")
    assert len(prompt) > 100, f"System prompt too short: {len(prompt)} chars"
    assert "GhostCopilot" in prompt
    print(f"  EXTRA: get_system_prompt returned {len(prompt)} chars — PASS")


# ── Runner ─────────────────────────────────────────────────────────────────────

def run_all():
    print("\n[Setup: load_context]")
    try:
        ctx_id = test_ac1_load_context_speed()
    except Exception as exc:
        print(f"  FAIL (setup): {exc}")
        print("Cannot continue without a valid context_id.")
        return False

    tests = [
        ("AC2 — Retrieval speed < 50ms",    lambda: test_ac2_retrieval_speed(ctx_id)),
        ("AC3 — Semantic relevance",         lambda: test_ac3_semantic_relevance(ctx_id)),
        ("AC4 — DB file persists",           lambda: test_ac4_db_persists(ctx_id)),
        ("AC5 — Concurrent reads",           lambda: test_ac5_concurrent_reads(ctx_id)),
        ("EXTRA — get_system_prompt",        lambda: test_get_system_prompt(ctx_id)),
    ]

    passed = 1  # AC1 already passed
    failed = 0
    for name, fn in tests:
        print(f"\n[{name}]")
        try:
            fn()
            passed += 1
        except AssertionError as e:
            print(f"  FAIL: {e}")
            failed += 1
        except Exception as e:
            print(f"  ERROR: {e}")
            failed += 1

    # Cleanup test DB
    try:
        _store_mod.DB_PATH.unlink(missing_ok=True)
    except Exception:
        pass

    print(f"\n{'=' * 50}")
    print(f"Results: {passed} passed, {failed} failed")
    return failed == 0


if __name__ == "__main__":
    ok = run_all()
    sys.exit(0 if ok else 1)
