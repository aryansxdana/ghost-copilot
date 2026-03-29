"""
services/orchestrator/question_detector.py
MOD-08: Heuristic classifier to decide when the interviewer has asked a question
that warrants an LLM-generated hint.

Design goal: near-zero latency (regex/string ops only — no ML inference here).
False positives waste LLM budget; false negatives miss opportunities.
Tuned for technical interview speech patterns.
"""

from __future__ import annotations

# Phrase patterns that strongly suggest an interview question / prompt.
# Ordered roughly by specificity (longer phrases first to reduce partial matches).
_QUESTION_PHRASES: tuple[str, ...] = (
    # Direct technical asks
    "how would you implement",
    "how would you design",
    "how would you approach",
    "can you explain",
    "can you walk me through",
    "walk me through",
    "tell me about",
    "tell me how",
    "describe how",
    "describe your",
    "what is your approach",
    "what approach would you",
    "what is the difference between",
    "what are the differences",
    "what is",
    "what are",
    "why would you",
    "when would you",
    "how does",
    "how do you",
    # Coding / problem-solving
    "write a function",
    "write a program",
    "write code",
    "implement",
    "code a",
    "solve this",
    "solve the",
    "given this problem",
    "given an array",
    "given a list",
    "given a string",
    "find the",
    "return the",
    "design a",
    "design an",
    # Experience / behavioural
    "have you ever",
    "have you worked",
    "tell me about a time",
    "give me an example",
    "describe a situation",
    "what experience do you have",
    "difference between",
)

_MIN_WORD_COUNT = 4   # Very short utterances can't be meaningful questions


def is_question_or_prompt(text: str) -> bool:
    """
    Return True if `text` looks like an interview question or coding prompt.

    Heuristics applied (in order):
      1. Ends with '?' → almost certainly a question.
      2. Too short (< 4 words) → skip to avoid false positives.
      3. Contains any phrase from _QUESTION_PHRASES → treat as question.

    Designed to be fast (< 0.1 ms per call) and conservative: when in doubt,
    return False and let the interviewer's next utterance confirm intent.
    """
    stripped = text.strip()
    if not stripped:
        return False

    # Rule 1: explicit question mark
    if stripped.endswith("?"):
        return True

    lower = stripped.lower()

    # Rule 2: too short to be a substantive question
    if len(lower.split()) < _MIN_WORD_COUNT:
        return False

    # Rule 3: phrase matching
    return any(phrase in lower for phrase in _QUESTION_PHRASES)
