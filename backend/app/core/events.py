from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextvars import ContextVar, Token
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import threading
from typing import Literal


ChangeTopic = Literal[
    "career_vault",
    "application_project",
    "resume",
    "cover_letter",
    "template",
    "asset",
    "settings",
]
ChangeOrigin = Literal["ui", "mcp", "api"]

ALLOWED_ORIGINS: frozenset[str] = frozenset({"ui", "mcp", "api"})

_request_origin_var: ContextVar[str] = ContextVar("tailorcv_request_origin", default="api")


def normalize_origin(raw: str | None) -> ChangeOrigin:
    cleaned = (raw or "").strip().lower()
    if cleaned in ALLOWED_ORIGINS:
        return cleaned  # type: ignore[return-value]
    return "api"


def set_request_origin(raw: str | None) -> Token[str]:
    return _request_origin_var.set(normalize_origin(raw))


def reset_request_origin(token: Token[str]) -> None:
    _request_origin_var.reset(token)


def get_request_origin() -> ChangeOrigin:
    return normalize_origin(_request_origin_var.get())


@dataclass(frozen=True)
class ChangeEvent:
    """Structured real-time mutation notification emitted over SSE."""

    seq: int
    topic: ChangeTopic
    action: str
    record_id: str
    version: int | None
    origin: ChangeOrigin
    timestamp: str

    def to_sse_frame(self) -> str:
        payload = json.dumps(asdict(self), separators=(",", ":"))
        return f"id: {self.seq}\nevent: change\ndata: {payload}\n\n"


class ChangeEventBroker:
    """Thread-safe pub/sub broker delivering change notifications to async SSE listeners."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seq = 0
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[ChangeEvent]]] = set()

    def publish(
        self,
        topic: ChangeTopic,
        action: str,
        record_id: str,
        *,
        version: int | None = None,
        origin: str | None = None,
    ) -> ChangeEvent:
        with self._lock:
            self._seq += 1
            event = ChangeEvent(
                seq=self._seq,
                topic=topic,
                action=action,
                record_id=str(record_id),
                version=version,
                origin=normalize_origin(origin or get_request_origin()),
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
            subscribers = list(self._subscribers)

        for loop, queue in subscribers:
            if loop.is_closed():
                continue
            try:
                loop.call_soon_threadsafe(self._enqueue_drop_oldest, queue, event)
            except RuntimeError:
                pass
        return event

    @staticmethod
    def _enqueue_drop_oldest(queue: asyncio.Queue[ChangeEvent], event: ChangeEvent) -> None:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            pass

    async def subscribe(
        self, *, keepalive_seconds: float = 15.0
    ) -> AsyncIterator[str]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[ChangeEvent] = asyncio.Queue(maxsize=128)
        entry = (loop, queue)
        with self._lock:
            self._subscribers.add(entry)
        try:
            yield ": connected\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=keepalive_seconds)
                    yield event.to_sse_frame()
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            with self._lock:
                self._subscribers.discard(entry)


_event_broker = ChangeEventBroker()


def get_event_broker() -> ChangeEventBroker:
    return _event_broker


def publish_change_event(
    topic: ChangeTopic,
    action: str,
    record_id: str,
    *,
    version: int | None = None,
    origin: str | None = None,
) -> ChangeEvent:
    return _event_broker.publish(
        topic=topic,
        action=action,
        record_id=record_id,
        version=version,
        origin=origin,
    )
