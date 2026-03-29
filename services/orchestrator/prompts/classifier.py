"""
services/orchestrator/prompts/classifier.py
MOD-11: Question type classifier — determines prompt template to use.

Zero-latency design: pure string operations, no ML inference.
"""

from __future__ import annotations

from enum import Enum


class QuestionType(Enum):
    BEHAVIORAL    = "behavioral"
    CODING        = "coding"
    SYSTEM_DESIGN = "system_design"
    GENERAL_TECH  = "general_tech"
    SMALL_TALK    = "small_talk"
    UNKNOWN       = "unknown"


# ── Signal phrase tables ───────────────────────────────────────────────────────
# Ordered longest-first to avoid partial shadowing by shorter substrings.

_CODING_SIGNALS: tuple[str, ...] = (
    "write a function",
    "write a program",
    "write code",
    "write an algorithm",
    "implement a function",
    "implement an algorithm",
    "implement a class",
    "given an array",
    "given a list",
    "given a string",
    "given a linked list",
    "given a tree",
    "given a graph",
    "time complexity",
    "space complexity",
    "big o",
    "optimize this",
    "find the",
    "return the",
    "function that",
    "code a",
    "leetcode",
    "hackerrank",
    "coderpad",
    "implement",
    "algorithm",
    "solve",
    "code",
)

_BEHAVIORAL_SIGNALS: tuple[str, ...] = (
    "tell me about a time",
    "describe a situation",
    "give me an example",
    "give me a specific example",
    "how did you handle",
    "walk me through a time",
    "walk me through a situation",
    "have you ever had to",
    "greatest strength",
    "biggest strength",
    "greatest weakness",
    "biggest weakness",
    "why do you want",
    "why are you leaving",
    "what motivates you",
    "tell me about yourself",
    "where do you see yourself",
)

_SYSTEM_DESIGN_SIGNALS: tuple[str, ...] = (
    "design a system",
    "design an architecture",
    "design twitter",
    "design uber",
    "design instagram",
    "design youtube",
    "design a url shortener",
    "design a rate limiter",
    "design a cache",
    "design a database",
    "design an api",
    "how would you build",
    "how would you architect",
    "how would you scale",
    "distributed system",
    "microservices",
    "load balancer",
    "database design",
    "api design",
    "system design",
    "architect",
    "scalable",
)

_TECH_SIGNALS: tuple[str, ...] = (
    "what is the difference between",
    "what are the differences",
    "explain how",
    "can you explain",
    "how does",
    "how do",
    "what is",
    "what are",
    "why does",
    "when would you use",
    "pros and cons",
    "advantages and disadvantages",
    "explain",
)

_SMALL_TALK_MIN_WORDS = 5


def classify(text: str) -> QuestionType:
    """
    Classify an interview utterance into a QuestionType.

    Classification order (first match wins):
      1. Too short → SMALL_TALK
      2. Contains coding signal → CODING
      3. Contains behavioral signal → BEHAVIORAL
      4. Contains system design signal → SYSTEM_DESIGN
      5. Contains tech signal → GENERAL_TECH
      6. Has a '?' → UNKNOWN (question we couldn't classify)
      7. Fallback → SMALL_TALK

    Designed to run in < 0.1ms — no regex, no model inference.
    """
    stripped = text.strip()
    if not stripped:
        return QuestionType.SMALL_TALK

    lower = stripped.lower()
    word_count = len(lower.split())

    if word_count < _SMALL_TALK_MIN_WORDS:
        return QuestionType.SMALL_TALK

    if any(s in lower for s in _CODING_SIGNALS):
        return QuestionType.CODING

    if any(s in lower for s in _BEHAVIORAL_SIGNALS):
        return QuestionType.BEHAVIORAL

    if any(s in lower for s in _SYSTEM_DESIGN_SIGNALS):
        return QuestionType.SYSTEM_DESIGN

    if any(s in lower for s in _TECH_SIGNALS):
        return QuestionType.GENERAL_TECH

    if "?" in lower:
        return QuestionType.UNKNOWN

    return QuestionType.SMALL_TALK
