"""
services/orchestrator/prompts/formatter.py
MOD-11: Post-processor for raw LLM output.

Normalises any bullet format (-, *, •, 1., etc.) to • and enforces a
max-bullet cap so the overlay UI never overflows.
"""

from __future__ import annotations

import re

_BULLET_RE  = re.compile(r"^[-*–•]\s+")
_NUMBER_RE  = re.compile(r"^\d+[.)]\s+")
_MAX_BULLETS = 6


def format_response(raw_text: str) -> str:
    """
    Post-process raw LLM output into clean • bullet points.

    Handles:
      - Lines already starting with -, *, –, •
      - Numbered list items (1. 2) 3.)
      - Plain prose sentences (no bullet prefix) → adds •
      - Duplicate bullets (by first-40-chars key)
      - Empty/whitespace-only lines (skipped)

    Returns at most _MAX_BULLETS lines, joined by newline.
    """
    lines = raw_text.strip().splitlines()
    cleaned: list[str] = []

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        # Normalise known bullet prefixes to •
        line = _BULLET_RE.sub("• ", line)
        line = _NUMBER_RE.sub("• ", line)

        # If still no bullet, add one
        if not line.startswith("•"):
            line = f"• {line}"

        cleaned.append(line)

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for line in cleaned:
        key = line.lower()[:40]
        if key not in seen:
            seen.add(key)
            unique.append(line)

    return "\n".join(unique[:_MAX_BULLETS])


def estimate_tokens(text: str) -> int:
    """
    Rough token count estimate: ~0.75 tokens per word.
    Useful for budget checks before sending to the LLM.
    """
    return max(1, int(len(text.split()) * 0.75))
