"""
services/orchestrator/main.py
MOD-08: FastAPI orchestrator — full pipeline wired in.
MOD-10: /vision-update endpoint stores vision context on session.
MOD-11: _on_start_session stores _resume_text and _jd_text on session
        so pipeline._extract_resume/jd() can feed build_messages().
        Version bumped to 0.5.0.

Endpoints:
  GET  /health            — liveness probe
  WS   /ws                — bidirectional control + token stream (IC-01)
  WS   /audio-ingest      — binary PCM16 from Rust audio relay (IC-06)
  POST /vision-update     — Electron pushes IC-05 vision results (MOD-10)
  WS   /debug/inject      — mock transcript injection (development only, GAP-05)
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from config import ORCHESTRATOR_PORT, GHOST_ENV
from pipeline import process_audio_stream
from rag.store import load_context
from session import session_manager
from ws_manager import manager, dispatch_message

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("orchestrator")

# ── FastAPI app ───────────────────────────────────────────────────────────────
app = FastAPI(title="GhostCopilot Orchestrator", version="0.5.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Health endpoint ───────────────────────────────────────────────────────────

@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": "0.5.0",
        "service": "ghostcopilot-orchestrator",
        "ws_sessions": manager.active_count,
        "active_sessions": session_manager.count,
        "env": GHOST_ENV,
    }


# ── /ws — bidirectional control + token stream (IC-01) ───────────────────────

@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket) -> None:
    session_id = str(uuid.uuid4())
    await manager.connect(session_id, websocket)

    session = session_manager.create(session_id)
    session.frontend_ws = websocket

    await manager.send(session_id, {
        "type": "STATUS",
        "message": f"Connected — session {session_id[:8]}",
    })

    pipeline_task: asyncio.Task | None = None

    try:
        while True:
            raw = await websocket.receive()

            if raw.get("type") == "websocket.disconnect":
                break

            if "text" in raw:
                try:
                    msg: dict[str, Any] = json.loads(raw["text"])
                except json.JSONDecodeError:
                    logger.warning("Malformed JSON from session=%s", session_id[:8])
                    continue

                await dispatch_message(
                    session_id,
                    msg,
                    on_start_session=lambda sid, m: _on_start_session(sid, m, session),
                    on_stop_session=lambda sid: _on_stop_session(sid, session),
                )

    except WebSocketDisconnect:
        pass
    finally:
        session.active = False
        try:
            session._audio_queue.put_nowait(None)
        except asyncio.QueueFull:
            pass
        if pipeline_task and not pipeline_task.done():
            pipeline_task.cancel()
        await manager.disconnect(session_id)
        session_manager.delete(session_id)
        logger.info("Session %s cleaned up", session_id[:8])


async def _on_start_session(session_id: str, msg: dict[str, Any], session) -> None:
    """
    Handle START_SESSION:
      - Load RAG context (resume + JD)
      - Store raw texts on session for build_messages() (MOD-11)
      - Spawn per-session pipeline coroutine
    """
    resume_id = msg.get("resume_id", "")
    jd_text   = msg.get("jd_text", "")

    logger.info("START_SESSION session=%s resume_id=%s", session_id[:8], resume_id or "(none)")

    try:
        context_id = load_context(resume_id, jd_text)
        session.context_id = context_id
        # MOD-11: store raw texts so pipeline can pass them to build_messages()
        session._resume_text = resume_id   # type: ignore[attr-defined]
        session._jd_text     = jd_text      # type: ignore[attr-defined]
        logger.info("RAG context loaded: %s", context_id[:8])
    except Exception as exc:
        logger.error("load_context failed: %s", exc)
        await manager.send(session_id, {
            "type": "ERROR",
            "code": "RAG_LOAD_FAIL",
            "message": f"Failed to load context: {exc}",
        })
        return

    asyncio.create_task(process_audio_stream(session))

    await manager.send(session_id, {
        "type": "STATUS",
        "message": "Session started — listening for audio…",
    })


async def _on_stop_session(session_id: str, session) -> None:
    logger.info("STOP_SESSION: session=%s", session_id[:8])
    session.active = False
    try:
        session._audio_queue.put_nowait(None)
    except asyncio.QueueFull:
        pass
    await manager.send(session_id, {"type": "STATUS", "message": "Session stopped."})


# ── /audio-ingest — binary PCM16 from Rust audio relay (IC-06) ───────────────

@app.websocket("/audio-ingest")
async def audio_ingest_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    logger.info("Audio relay connected")
    source = "loopback"

    try:
        while True:
            raw = await websocket.receive()
            if raw.get("type") == "websocket.disconnect":
                break

            if "text" in raw:
                try:
                    meta = json.loads(raw["text"])
                    if meta.get("type") == "AUDIO_META":
                        source = meta.get("source", "loopback")
                        logger.info("Audio source: %s @ %sHz", source, meta.get("sample_rate", "?"))
                except json.JSONDecodeError:
                    pass
                continue

            if "bytes" in raw and raw["bytes"]:
                chunk: bytes = raw["bytes"]
                for s in session_manager.all_active():
                    s.enqueue_audio(source, chunk)

    except WebSocketDisconnect:
        pass
    finally:
        logger.info("Audio relay disconnected")


# ── /vision-update — Electron pushes IC-05 vision results (MOD-10) ───────────

class VisionUpdateRequest(BaseModel):
    session_id: str | None = None
    result: dict


@app.post("/vision-update")
async def vision_update(req: VisionUpdateRequest) -> dict[str, Any]:
    session = session_manager.get(req.session_id) if req.session_id else None
    if session is None:
        active = session_manager.all_active()
        session = active[0] if active else None

    if session is None:
        return {"ok": False, "reason": "no_active_session"}

    session.last_vision_context = req.result  # type: ignore[attr-defined]
    logger.debug("Vision context updated for session=%s", session.session_id[:8])
    return {"ok": True, "session_id": session.session_id[:8]}


# ── /debug/inject — development only (GAP-05) ────────────────────────────────

if GHOST_ENV == "development":
    @app.websocket("/debug/inject")
    async def debug_inject(websocket: WebSocket) -> None:
        """Inject a mock transcript entry + optionally trigger LLM."""
        await websocket.accept()
        try:
            while True:
                raw = await websocket.receive()
                if raw.get("type") == "websocket.disconnect":
                    break
                if "text" not in raw:
                    continue
                try:
                    msg = json.loads(raw["text"])
                except json.JSONDecodeError:
                    continue

                sid     = msg.get("session_id")
                speaker = msg.get("speaker", "interviewer")
                text    = msg.get("text", "")

                session = session_manager.get(sid) if sid else None
                if session is None:
                    active = session_manager.all_active()
                    session = active[0] if active else None

                if session and text:
                    from session import TranscriptEntry
                    import time as _time
                    session.transcript.append(TranscriptEntry(
                        speaker=speaker, text=text,
                        timestamp_ms=int(_time.time() * 1000),
                    ))
                    if session.frontend_ws:
                        await session.frontend_ws.send_json(
                            {"type": "TRANSCRIPT", "speaker": speaker, "text": text}
                        )
                    from question_detector import is_question_or_prompt
                    from pipeline import _trigger_llm
                    if speaker == "interviewer" and is_question_or_prompt(text):
                        vision_ctx = getattr(session, "last_vision_context", None) or {}
                        asyncio.create_task(_trigger_llm(session, text, vision_result=vision_ctx))
                    await websocket.send_json({"status": "injected", "text": text})
                else:
                    await websocket.send_json({"status": "error", "reason": "no active session or empty text"})
        except WebSocketDisconnect:
            pass


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=ORCHESTRATOR_PORT,
                log_level="info", ws_ping_interval=20, ws_ping_timeout=10)
