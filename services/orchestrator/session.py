"""
services/orchestrator/session.py
MOD-08: Session state management.

Each frontend WebSocket connection maps to one Session.
The SessionManager singleton is imported by main.py and pipeline.py.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Optional

from fastapi import WebSocket


@dataclass
class TranscriptEntry:
    speaker: str          # 'interviewer' | 'candidate'
    text: str
    timestamp_ms: int


@dataclass
class Session:
    session_id: str
    context_id: Optional[str] = None
    transcript: list[TranscriptEntry] = field(default_factory=list)
    active: bool = True
    frontend_ws: Optional[WebSocket] = None

    # Per-session bounded audio queue (source, pcm_bytes).
    # Bounded to 200 items = 10 s of 50ms chunks (matches MOD-09 AUDIO_QUEUE_MAX).
    _audio_queue: asyncio.Queue = field(
        default_factory=lambda: asyncio.Queue(maxsize=200)
    )

    def enqueue_audio(self, source: str, chunk: bytes) -> None:
        """Non-blocking enqueue with drop-oldest backpressure."""
        if self._audio_queue.full():
            try:
                self._audio_queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            self._audio_queue.put_nowait((source, chunk))
        except asyncio.QueueFull:
            pass

    def transcript_as_text(self, last_n: int = 10) -> str:
        """Return the last N transcript turns as a readable string."""
        entries = self.transcript[-last_n:]
        lines = []
        for e in entries:
            label = "Interviewer" if e.speaker == "interviewer" else "You"
            lines.append(f"{label}: {e.text}")
        return "\n".join(lines)


class SessionManager:
    """Thread-safe (asyncio) registry for active sessions."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create(self, session_id: str) -> Session:
        s = Session(session_id=session_id)
        self._sessions[session_id] = s
        return s

    def get(self, session_id: str) -> Optional[Session]:
        return self._sessions.get(session_id)

    def delete(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def all_active(self) -> list[Session]:
        return [s for s in self._sessions.values() if s.active]

    @property
    def count(self) -> int:
        return len(self._sessions)


# Module-level singleton — import this everywhere.
session_manager = SessionManager()
