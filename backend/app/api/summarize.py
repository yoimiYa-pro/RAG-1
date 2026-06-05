"""Summarization SSE endpoint (R2)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import SummarizeDep
from app.api.sse import format_sse_event
from app.schemas.api import SummarizeRequest

router = APIRouter(tags=["summarize"])


async def _summarize_event_stream(
    summarize: SummarizeDep,
    document_id: str | None,
    topic: str | None,
) -> AsyncIterator[str]:
    async for event in summarize.summarize_stream(
        document_id=document_id,
        topic=topic,
    ):
        yield format_sse_event(event)


@router.post("/summarize")
async def summarize_stream(
    body: SummarizeRequest,
    summarize: SummarizeDep,
) -> StreamingResponse:
    """Stream document/topic summary as SSE."""
    return StreamingResponse(
        _summarize_event_stream(summarize, body.document_id, body.topic),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
