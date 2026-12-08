"""WebSocket connection manager and publish/subscribe hub.

Channels
  quotes:<SYMBOL>  price ticks (any authenticated user)
  account          account summary every few seconds (any authenticated user)
  system           platform-wide events, e.g. emergency stop (any authenticated user)
  notifications    the user's own notifications
  signals          the user's own strategy signals

Services run in worker threads, so `publish` is thread-safe: it hands the
message to the event loop with call_soon_threadsafe.
"""

import asyncio
import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from fastapi import WebSocket

from backend.core.timeutil import utcnow

logger = logging.getLogger("backend.ws")

PUBLIC_CHANNELS = {"account", "system"}
USER_CHANNELS = {"notifications", "signals"}
QUOTE_PREFIX = "quotes:"


@dataclass(eq=False)
class Connection:
    websocket: WebSocket
    user_id: str
    role: str
    token_expires: datetime
    subscriptions: set[str] = field(default_factory=set)
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=500))
    dropped: int = 0


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: set[Connection] = set()
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    # ---------- registry ----------

    def register(self, conn: Connection) -> None:
        with self._lock:
            self._connections.add(conn)
        logger.info("WebSocket connected", extra={"user_id": conn.user_id, "connections": len(self._connections)})

    def unregister(self, conn: Connection) -> None:
        with self._lock:
            self._connections.discard(conn)
        logger.info("WebSocket disconnected", extra={"user_id": conn.user_id, "connections": len(self._connections)})

    @property
    def connection_count(self) -> int:
        return len(self._connections)

    def subscribed_symbols(self) -> set[str]:
        with self._lock:
            return {c[len(QUOTE_PREFIX):] for conn in self._connections for c in conn.subscriptions if c.startswith(QUOTE_PREFIX)}

    def has_subscribers(self, channel: str) -> bool:
        with self._lock:
            return any(channel in c.subscriptions for c in self._connections)

    # ---------- publishing ----------

    def publish(self, channel: str, data: Any, user_id: str | None = None) -> None:
        """Send an event to every connection subscribed to `channel` (only `user_id`'s, if given)."""
        message = {"type": "event", "channel": channel, "data": data, "ts": utcnow().isoformat()}
        with self._lock:
            targets = [c for c in self._connections
                       if channel in c.subscriptions and (user_id is None or c.user_id == user_id)]
        if not targets or self._loop is None or self._loop.is_closed():
            return
        for conn in targets:
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is self._loop:
                self._enqueue(conn, message)
            else:
                self._loop.call_soon_threadsafe(self._enqueue, conn, message)

    def _enqueue(self, conn: Connection, message: dict) -> None:
        try:
            conn.queue.put_nowait(message)
        except asyncio.QueueFull:
            conn.dropped += 1
            if conn.dropped == 1:
                logger.warning("WebSocket client too slow; dropping messages", extra={"user_id": conn.user_id})
