"""
services/orchestrator/ws_manager.py
MOD-09: WebSocket connection manager for the FastAPI orchestrator.

Manages all active frontend connections with:
  - Per-session connection tracking
  - Heartbeat PING/PONG handling
  - Graceful dead-connection cleanup
  - Broadcast to all active sessions (for future multi-device support)
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger("ws_manager")


class ConnectionManager:
    """Thread-safe (asyncio) manager for active WebSocket connections."""

    def __init__(self) -> None:
        # session_id → WebSocket
        self._connections: dict[str, WebSocket] = {}
        self._lock = asyncio.Lock()

    # ── Lifecycle ─────────────────────────────────────────────────────────

    async def connect(self, session_id: str, ws: WebSocket) -> None:
        """Accept and register a new connection."""
        await ws.accept()
        async with self._lock:
            self._connections[session_id] = ws
        logger.info("WS connected: session=%s  total=%d", session_id, len(self._connections))

    async def disconnect(self, session_id: str) -> None:
        """Remove a connection (idempotent)."""
        async with self._lock:
            self._connections.pop(session_id, None)
        logger.info("WS disconnected: session=%s  total=%d", session_id, len(self._connections))

    # ── Send helpers ──────────────────────────────────────────────────────

    async def send(self, session_id: str, data: dict[str, Any]) -> bool:
        """
        Send a JSON message to one session.
        Returns False if the session is gone (caller should clean up).
        """
        async with self._lock:
            ws = self._connections.get(session_id)
        if ws is None:
            return False
        try:
            await ws.send_json(data)
            return True
        except Exception as exc:
            logger.warning("send failed for session=%s: %s", session_id, exc)
            await self.disconnect(session_id)
            return False

    async def send_bytes(self, session_id: str, data: bytes) -> bool:
        """Send raw binary frame to one session (for future audio-back use)."""
        async with self._lock:
            ws = self._connections.get(session_id)
        if ws is None:
            return False
        try:
            await ws.send_bytes(data)
            return True
        except Exception as exc:
            logger.warning("send_bytes failed for session=%s: %s", session_id, exc)
            await self.disconnect(session_id)
            return False

    async def broadcast(self, data: dict[str, Any]) -> None:
        """Send a JSON message to all connected sessions."""
        async with self._lock:
            sessions = list(self._connections.keys())
        dead: list[str] = []
        for sid in sessions:
            ok = await self.send(sid, data)
            if not ok:
                dead.append(sid)
        for sid in dead:
            await self.disconnect(sid)

    # ── Heartbeat ─────────────────────────────────────────────────────────

    async def handle_ping(self, session_id: str, ts: int) -> None:
        """Respond to a PING with a PONG carrying the same timestamp."""
        await self.send(session_id, {"type": "PONG", "ts": ts})

    # ── Introspection ─────────────────────────────────────────────────────

    @property
    def active_count(self) -> int:
        return len(self._connections)

    def has_session(self, session_id: str) -> bool:
        return session_id in self._connections


# ── Module-level singleton used by main.py ────────────────────────────────────
manager = ConnectionManager()


# ── Message dispatch helper ───────────────────────────────────────────────────

async def dispatch_message(
    session_id: str,
    msg: dict[str, Any],
    *,
    on_start_session=None,
    on_stop_session=None,
    on_audio_bytes=None,
) -> None:
    """
    Route an incoming control message from the frontend to the right handler.
    Audio bytes are handled separately in the /audio-ingest endpoint.

    Callers pass optional async callbacks; unrecognised message types are logged
    and silently ignored (forward-compatible with new message types).
    """
    msg_type = msg.get("type")

    match msg_type:
        case "PING":
            await manager.handle_ping(session_id, msg.get("ts", int(time.time() * 1000)))

        case "START_SESSION":
            if on_start_session:
                await on_start_session(session_id, msg)

        case "STOP_SESSION":
            if on_stop_session:
                await on_stop_session(session_id)

        case "TOGGLE_HOTKEY":
            # No-op at WebSocket layer; MOD-12 handles this via IPC
            pass

        case _:
            logger.debug("Unhandled message type '%s' from session=%s", msg_type, session_id)
