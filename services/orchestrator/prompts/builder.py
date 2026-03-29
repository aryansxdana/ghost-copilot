"""
services/orchestrator/prompts/builder.py
MOD-11: Assembles the final (system, user) message list for LLM calls.

Replaces the inline prompt construction in pipeline._trigger_llm() (MOD-08).
Integrates vision context (MOD-10) and transcript tail into the user prompt.
"""

from __future__ import annotations

from .classifier import QuestionType, classify
from .templates import (
    BASE_SYSTEM,
    CODING_USER,
    BEHAVIORAL_USER,
    SYSTEM_DESIGN_USER,
    GENERAL_TECH_USER,
    UNKNOWN_USER,
)

# Map question type → user prompt template
_USER_TEMPLATES: dict[QuestionType, str] = {
    QuestionType.CODING:        CODING_USER,
    QuestionType.BEHAVIORAL:    BEHAVIORAL_USER,
    QuestionType.SYSTEM_DESIGN: SYSTEM_DESIGN_USER,
    QuestionType.GENERAL_TECH:  GENERAL_TECH_USER,
    QuestionType.UNKNOWN:       UNKNOWN_USER,
}

# Token budget guards (rough word counts)
_MAX_RESUME_WORDS  = 250   # ~333 tokens
_MAX_JD_WORDS      = 120   # ~160 tokens
_MAX_CONTEXT_WORDS = 200   # ~267 tokens


def _trim(text: str, max_words: int) -> str:
    """Trim text to roughly max_words words, appending '…' if truncated."""
    if not text:
        return "Not provided."
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words]) + " …"


def build_messages(
    question: str,
    resume_snippet: str,
    jd_snippet: str,
    rag_context: list[str],
    vision_context: str = "",
    transcript_tail: list[dict] | None = None,
) -> tuple[list[dict] | None, QuestionType]:
    """
    Assemble the (messages, question_type) pair for the LLM.

    Returns:
        (None, QuestionType.SMALL_TALK)  — if the question should be ignored
        ([system_msg, user_msg], qtype)  — otherwise

    Args:
        question:        Raw interviewer utterance.
        resume_snippet:  Raw resume text (trimmed internally).
        jd_snippet:      Raw job description text (trimmed internally).
        rag_context:     Top-k relevant chunks from RAG store.
        vision_context:  Pre-formatted string from vision_client.format_vision_context().
        transcript_tail: Last N transcript entries as {"speaker": ..., "text": ...} dicts.
    """
    q_type = classify(question)

    if q_type == QuestionType.SMALL_TALK:
        return None, q_type

    # ── System prompt ──────────────────────────────────────────────────────────
    system_content = BASE_SYSTEM.format(
        resume_snippet=_trim(resume_snippet, _MAX_RESUME_WORDS),
        jd_snippet=_trim(jd_snippet, _MAX_JD_WORDS),
    )

    # ── Context block ──────────────────────────────────────────────────────────
    rag_text = "\n".join(f"- {c}" for c in rag_context) if rag_context else "No specific context retrieved."
    context_block = _trim(rag_text, _MAX_CONTEXT_WORDS)

    # Prepend vision context when present (MOD-10)
    if vision_context:
        context_block = f"{vision_context}\n\n{context_block}"

    # ── User prompt ────────────────────────────────────────────────────────────
    template = _USER_TEMPLATES.get(q_type, UNKNOWN_USER)
    user_content = template.format(question=question, context=context_block)

    # Prepend last 3 transcript turns for conversational grounding
    if transcript_tail:
        recent_turns = transcript_tail[-3:]
        turns_text = "\n".join(
            f"{'Interviewer' if t['speaker'] == 'interviewer' else 'Candidate'}: {t['text']}"
            for t in recent_turns
        )
        user_content = f"RECENT CONVERSATION:\n{turns_text}\n\n{user_content}"

    messages = [
        {"role": "system", "content": system_content},
        {"role": "user",   "content": user_content},
    ]
    return messages, q_type
