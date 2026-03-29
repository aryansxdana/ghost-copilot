"""
services/orchestrator/config.py
MOD-08: Central Orchestrator — configuration loader.

Reads from environment / .env file.
All other orchestrator modules import from here; never read os.getenv directly.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from repo root (two levels up from this file)
_env_path = Path(__file__).parent.parent.parent / "config" / ".env"
if _env_path.exists():
    load_dotenv(dotenv_path=_env_path)
else:
    load_dotenv()  # Fall back to CWD / system env

# ── Ports ──────────────────────────────────────────────────────────────────────
ORCHESTRATOR_PORT: int = int(os.getenv("ORCHESTRATOR_PORT", "8000"))
LLM_PORT: int = int(os.getenv("LLM_PORT", "8001"))
ASR_PORT: int = int(os.getenv("ASR_PORT", "9000"))

# ── Service URLs ───────────────────────────────────────────────────────────────
LLM_URL: str = f"http://localhost:{LLM_PORT}/v1/chat/completions"
LLM_MODEL: str = os.getenv("LLM_MODEL_ALIAS", "qwen3-8b")
ASR_URL: str = f"ws://localhost:{ASR_PORT}/v1/realtime"

# ── VAD tuning ─────────────────────────────────────────────────────────────────
VAD_SILENCE_MS: int = int(os.getenv("VAD_SILENCE_THRESHOLD_MS", "500"))
VAD_THRESHOLD: float = float(os.getenv("VAD_SPEECH_THRESHOLD", "0.5"))

# ── RAG ────────────────────────────────────────────────────────────────────────
RAG_TOP_K: int = int(os.getenv("RAG_TOP_K", "3"))

# ── Misc ───────────────────────────────────────────────────────────────────────
GHOST_ENV: str = os.getenv("GHOST_ENV", "development")
MIN_UTTERANCE_BYTES: int = 1_600  # < 100 ms of audio → skip ASR

# ── Cloud fallback (GAP-04 BYOK) ───────────────────────────────────────────────
OPENAI_API_KEY: str | None = os.getenv("OPENAI_API_KEY")
