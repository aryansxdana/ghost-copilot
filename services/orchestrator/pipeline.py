"""
services/orchestrator/pipeline.py
MOD-08: Core async pipeline — Audio → VAD → ASR → LLM → Frontend WebSocket.
MOD-10: Vision context injected into _trigger_llm() when available.
MOD-11: _trigger_llm() now uses build_messages() from the prompts package
        instead of inline prompt construction. format_response() applied to
        each complete LLM response before streaming to frontend.

Event loop:
  audio chunk → VAD → (EOT) → ASR → transcript → (question?) → LLM → WS
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import AsyncIterator

from asr_client import transcribe_utterance
from config import VAD_SILENCE_MS, VAD_THRESHOLD, RAG_TOP_K, MIN_UTTERANCE_BYTES
from llm_client import stream_completion
from prompts import build_messages, format_response, QuestionType
from question_detector import is_question_or_prompt
from rag.store import retrieve_relevant, get_system_prompt
from session import Session, TranscriptEntry
from vad.utterance_buffer import UtteranceBuffer
from vision_client import format_vision_context, is_vision_available

logger = logging.getLogger("pipeline")

# ── Shared audio queue constant (MOD-09 artefact — kept for backward compat) ──
AUDIO_QUEUE_MAX = 200


def enqueue_audio(source: str, chunk: bytes) -> None:
    """Legacy non-blocking enqueue (MOD-09 API). No-op outside session context."""
    pass


async def audio_chunks(queue: asyncio.Queue) -> AsyncIterator[tuple[str, bytes]]:
    """Async generator yielding (source, pcm_bytes) from a session audio queue."""
    while True:
        item = await queue.get()
        if item is None:
            queue.task_done()
            break
        source, chunk = item
        yield source, chunk
        queue.task_done()


# ── Main session pipeline ──────────────────────────────────────────────────────

async def process_audio_stream(session: Session) -> None:
    """Entry point for the per-session pipeline task (spawned by main.py)."""
    mic_buf  = UtteranceBuffer(silence_threshold_ms=VAD_SILENCE_MS, speech_threshold=VAD_THRESHOLD)
    loop_buf = UtteranceBuffer(silence_threshold_ms=VAD_SILENCE_MS, speech_threshold=VAD_THRESHOLD)

    logger.info("Pipeline started for session=%s", session.session_id[:8])

    while session.active:
        try:
            item = await asyncio.wait_for(session._audio_queue.get(), timeout=1.0)
        except asyncio.TimeoutError:
            continue

        if item is None:
            break

        source, chunk = item
        session._audio_queue.task_done()

        buf = mic_buf if source == "mic" else loop_buf
        _, is_eou = buf.ingest_50ms(chunk)

        if not is_eou:
            continue

        audio_bytes = buf.flush()
        if len(audio_bytes) < MIN_UTTERANCE_BYTES:
            continue

        speaker = "candidate" if source == "mic" else "interviewer"

        try:
            text = await asyncio.wait_for(transcribe_utterance(audio_bytes), timeout=2.0)
        except asyncio.TimeoutError:
            logger.warning("ASR timeout for session=%s", session.session_id[:8])
            await _send_to_frontend(session, {
                "type": "ERROR", "code": "ASR_TIMEOUT",
                "message": "Transcription timed out — try again",
            })
            continue

        if not text.strip():
            continue

        entry = TranscriptEntry(speaker=speaker, text=text, timestamp_ms=int(time.time() * 1000))
        session.transcript.append(entry)

        await _send_to_frontend(session, {"type": "TRANSCRIPT", "speaker": speaker, "text": text})

        if speaker == "interviewer" and is_question_or_prompt(text):
            vision_ctx = getattr(session, "last_vision_context", None) or {}
            asyncio.create_task(_trigger_llm(session, text, vision_result=vision_ctx))

    logger.info("Pipeline stopped for session=%s", session.session_id[:8])


async def _trigger_llm(
    session: Session,
    question: str,
    vision_result: dict | None = None,
) -> None:
    """
    Build a prompt via build_messages() and stream LLM tokens to the frontend.

    MOD-11: Uses prompts.build_messages() for type-aware prompt construction.
            Returns early (no LLM call) if classify() returns SMALL_TALK.
    MOD-10: Injects vision context when present.
    """
    if not session.context_id:
        return

    # ── RAG retrieval ──────────────────────────────────────────────────────────
    try:
        relevant_chunks = retrieve_relevant(session.context_id, question, top_k=RAG_TOP_K)
    except Exception as exc:
        logger.error("RAG retrieve_relevant failed: %s", exc)
        relevant_chunks = []

    # ── Vision context (MOD-10) ───────────────────────────────────────────────
    vision_section = ""
    if vision_result and is_vision_available(vision_result):
        vision_section = format_vision_context(vision_result)

    # ── Resume / JD snippets from RAG store ───────────────────────────────────
    try:
        system_prompt_raw = get_system_prompt(session.context_id, query=question)
    except Exception as exc:
        logger.error("get_system_prompt failed: %s", exc)
        system_prompt_raw = ""

    # ── MOD-11: type-aware prompt construction ────────────────────────────────
    transcript_tail = [
        {"speaker": e.speaker, "text": e.text}
        for e in session.transcript[-3:]
    ]

    # Extract resume/JD from the RAG store context object for build_messages
    # (session.context carries these; we re-use get_system_prompt output as fallback)
    # build_messages handles its own system prompt; we pass what we have.
    messages, q_type = build_messages(
        question=question,
        resume_snippet=_extract_resume(session),
        jd_snippet=_extract_jd(session),
        rag_context=relevant_chunks,
        vision_context=vision_section,
        transcript_tail=transcript_tail,
    )

    # SMALL_TALK: suppress LLM call entirely (AC5)
    if messages is None:
        logger.debug("Classifier → SMALL_TALK, skipping LLM for session=%s", session.session_id[:8])
        return

    logger.debug("Prompt type=%s for session=%s", q_type.value, session.session_id[:8])

    # ── Stream tokens, collect for formatter ─────────────────────────────────
    raw_tokens: list[str] = []
    try:
        async for token in stream_completion(messages):
            raw_tokens.append(token)
            # Stream raw tokens immediately for low-latency display
            await _send_to_frontend(session, {"type": "TOKEN", "text": token, "done": False})
    except Exception as exc:
        logger.error("LLM streaming error: %s", exc)

    # Done sentinel — always sent even on error so UI resets spinner
    await _send_to_frontend(session, {"type": "TOKEN", "text": "", "done": True})

    # Post-process the full response and emit a FORMATTED message
    # (renderer can use this to replace the streamed text with clean bullets)
    if raw_tokens:
        full_text = "".join(raw_tokens)
        formatted = format_response(full_text)
        await _send_to_frontend(session, {"type": "FORMATTED_HINT", "text": formatted})
        logger.debug("Streamed %d tokens → %d bullets for session=%s",
                     len(raw_tokens), formatted.count("•"), session.session_id[:8])


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _send_to_frontend(session: Session, message: dict) -> None:
    if session.frontend_ws is None:
        return
    try:
        await session.frontend_ws.send_json(message)
    except Exception:
        pass


def _extract_resume(session: Session) -> str:
    """Pull raw resume text stored on the session (set during START_SESSION)."""
    return getattr(session, "_resume_text", "") or ""


def _extract_jd(session: Session) -> str:
    """Pull raw JD text stored on the session (set during START_SESSION)."""
    return getattr(session, "_jd_text", "") or ""


# ── Legacy stub (MOD-09) ──────────────────────────────────────────────────────

async def run_pipeline() -> None:
    """Legacy MOD-09 stub. Use process_audio_stream(session) instead."""
    logger.warning("run_pipeline() is a no-op stub. Use process_audio_stream(session).")
