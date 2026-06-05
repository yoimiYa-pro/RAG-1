"""Writing assistant SSE endpoint (R3)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import WritingDep
from app.api.sse import format_sse_event
from app.schemas.api import WriteRequest

router = APIRouter(tags=["write"])


async def _write_event_stream(
    writing: WritingDep,
    topic: str,
    requirements: str | None,
) -> AsyncIterator[str]:
    async for event in writing.write_stream(topic, requirements):
        yield format_sse_event(event)


@router.post("/write")
async def write_stream(
    body: WriteRequest,
    writing: WritingDep,
) -> StreamingResponse:
    """Stream writing draft as SSE."""
    return StreamingResponse(
        _write_event_stream(writing, body.topic, body.requirements),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
