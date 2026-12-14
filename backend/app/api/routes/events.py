from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.core.events import get_event_broker

router = APIRouter(prefix="/events", tags=["events"])


@router.get("")
async def stream_change_events() -> StreamingResponse:
    """Stream real-time domain change events via Server-Sent Events (SSE)."""
    broker = get_event_broker()
    return StreamingResponse(
        broker.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
