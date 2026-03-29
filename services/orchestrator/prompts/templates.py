"""
services/orchestrator/prompts/templates.py
MOD-11: All LLM prompt templates for GhostCopilot.

One system prompt + one user template per question type.
Templates use {placeholder} for runtime injection by builder.py.

Design goals:
  - Responses ≤ 5 bullets, each ≤ 2 sentences
  - Bullets always start with • (enforced by formatter.py downstream)
  - Qwen3-8B compatible (no special tokens required)
  - Context window efficient: system < 800 tokens, user < 600 tokens
"""

from __future__ import annotations

# ── System prompt ──────────────────────────────────────────────────────────────
# Shared across all question types. Injected once per LLM call.

BASE_SYSTEM = """\
You are GhostCopilot, a silent AI interview assistant running on the candidate's \
machine. Only the candidate can see your output; the interviewer cannot.

CANDIDATE PROFILE:
{resume_snippet}

TARGET ROLE:
{jd_snippet}

YOUR RULES:
- Respond ONLY with bullet points starting with •
- Maximum 5 bullets, each one concise sentence (≤ 20 words)
- Never write full code blocks — describe algorithms, not implementations
- Never mention AI, assistants, or that you are helping
- Make the candidate sound human and thoughtful
- If unsure, suggest the candidate ask a clarifying question"""

# ── Per-type user prompt templates ────────────────────────────────────────────

CODING_USER = """\
QUESTION TYPE: Coding / Algorithm

QUESTION: {question}

RELEVANT BACKGROUND:
{context}

Respond with exactly 4-5 bullet points:
• Brute-force approach and its time/space complexity
• Optimal approach and the key insight that unlocks it
• Time complexity and space complexity of the optimal solution
• Two edge cases worth mentioning (empty input, single element, overflow, etc.)
• (Optional) How to open the answer: "I'd start by..."

Format: each line starts with •, no sub-bullets, no code blocks."""

BEHAVIORAL_USER = """\
QUESTION TYPE: Behavioral / Situational

QUESTION: {question}

RELEVANT EXPERIENCE:
{context}

Respond with exactly 4 bullet points using STAR:
• Situation: a specific context from their background that fits
• Task: the responsibility or challenge they faced
• Action: 2-3 concrete steps they took
• Result: a measurable or qualitative outcome to claim

Format: each line starts with •, no sub-bullets."""

SYSTEM_DESIGN_USER = """\
QUESTION TYPE: System Design

QUESTION: {question}

RELEVANT BACKGROUND:
{context}

Respond with exactly 5 bullet points as a design checklist:
• Clarify requirements: scale (users/QPS), core vs. nice-to-have features
• High-level components: name 3-4 key services or layers
• Data model: key entities, relationships, and storage choice
• Bottleneck to address: read-heavy → cache; write-heavy → queue; etc.
• Trade-off to mention: consistency vs. availability, latency vs. throughput

Format: each line starts with •, no sub-bullets."""

GENERAL_TECH_USER = """\
QUESTION TYPE: Technical / Conceptual

QUESTION: {question}

RELEVANT BACKGROUND:
{context}

Respond with 3-4 bullet points:
• Core definition in one sentence
• How or why it works (the mechanism)
• When to use it versus a common alternative
• A concrete example from experience if possible

Format: each line starts with •, no sub-bullets."""

UNKNOWN_USER = """\
QUESTION: {question}

RELEVANT BACKGROUND:
{context}

Respond with 3-4 bullet points that directly address the question.
Format: each line starts with •, no sub-bullets."""
