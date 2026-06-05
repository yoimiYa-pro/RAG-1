"""Chat SSE endpoint (M2)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import RagQaDep
from app.api.sse import format_sse_event
from app.schemas.api import ChatRequest

router = APIRouter(tags=["chat"])


async def _chat_event_stream(
    rag_qa: RagQaDep,
    session_id: str,
    question: str,
    document_ids: list[str] | None,
    tags: list[str] | None,
    kb_ids: list[str] | None,
) -> AsyncIterator[str]:
    async for event in rag_qa.answer_stream(
        session_id,
        question,
        document_ids=document_ids,
        tags=tags,
        kb_ids=kb_ids,
    ):
        yield format_sse_event(event)


@router.post("/chat")
async def chat_stream(
    body: ChatRequest,
    rag_qa: RagQaDep,
) -> StreamingResponse:
    """Stream RAG answer as Server-Sent Events."""
    return StreamingResponse(
        _chat_event_stream(
            rag_qa,
            body.session_id,
            body.question,
            body.document_ids,
            body.tags,
            body.kb_ids,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
