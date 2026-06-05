"""IM26: SSE stage events (retrieving / generating) in answer_stream (offline)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.api.sse import format_sse_event
from app.orchestrators.conversation import create_conversation_manager
from app.orchestrators.rag_qa import (
    NO_EVIDENCE_MESSAGE,
    create_rag_qa_orchestrator,
)
from app.schemas.types import ChunkRecord, DocumentMeta, QAEvent
from app.services.retrieval import RetrievalService
from tests.fakes import FakeLLM
from tests.test_m4_rag_qa import (
    _FakeEmbedder,
    _MemoryDocumentRepository,
    _MemorySessionRepository,
    _scored_chunk,
)


async def _collect_events(stream: AsyncIterator[QAEvent]) -> list[QAEvent]:
    return [event async for event in stream]


class _FakeVectorStore:
    def __init__(self, chunks: list[Any]) -> None:
        self._chunks = chunks

    def upsert(self, points: list[Any]) -> None:
        pass

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[Any]:
        return self._chunks[:top_k]

    def delete_by_document(self, document_id: str) -> None:
        pass


@pytest.fixture
def conversation() -> Any:
    return create_conversation_manager(_MemorySessionRepository())


@pytest.fixture
def document_repo() -> _MemoryDocumentRepository:
    repo = _MemoryDocumentRepository()
    repo.create_document(
        DocumentMeta(
            id="doc-1",
            filename="手册.pdf",
            file_type="pdf",
            file_path="/fake/手册.pdf",
            file_hash="abc",
            status="indexed",
            chunk_count=1,
        )
    )
    repo.add_chunks(
        "doc-1",
        [
            ChunkRecord(
                id="chunk-1",
                document_id="doc-1",
                chunk_index=0,
                content="库内分块文本",
                position_meta={"page": 3},
            ),
        ],
    )
    return repo


def test_format_sse_event_stage_shape() -> None:
    frame = format_sse_event(QAEvent(event="stage", stage="retrieving"))
    assert "event: stage\n" in frame
    assert '"stage": "retrieving"' in frame


@pytest.mark.asyncio
async def test_answer_stream_default_off_no_stage_events(
    conversation: Any,
    document_repo: _MemoryDocumentRepository,
) -> None:
    chunk = _scored_chunk("chunk-1", content="依据片段")
    retrieval = RetrievalService(_FakeEmbedder(), _FakeVectorStore([chunk]), default_top_k=3)
    llm = FakeLLM(tokens=["答"])
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=llm,
        document_repo=document_repo,
        top_k=3,
        sse_stage_events_enabled=False,
    )
    session_id = conversation.create_session("im26-off")
    conversation.update_session_title(session_id, "im26-off", manual=True)

    events = await _collect_events(orchestrator.answer_stream(session_id, "问题"))

    assert [e.event for e in events] == ["token", "citations", "done"]
    assert all(e.event != "stage" for e in events)


@pytest.mark.asyncio
async def test_answer_stream_enabled_emits_stage_sequence(
    conversation: Any,
    document_repo: _MemoryDocumentRepository,
) -> None:
    chunk = _scored_chunk("chunk-1", content="依据片段")
    retrieval = RetrievalService(_FakeEmbedder(), _FakeVectorStore([chunk]), default_top_k=3)
    llm = FakeLLM(tokens=["你", "好"])
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=llm,
        document_repo=document_repo,
        top_k=3,
        sse_stage_events_enabled=True,
    )
    session_id = conversation.create_session("im26-on")
    conversation.update_session_title(session_id, "im26-on", manual=True)

    events = await _collect_events(orchestrator.answer_stream(session_id, "问题"))

    assert [e.event for e in events] == [
        "stage",
        "stage",
        "token",
        "token",
        "citations",
        "done",
    ]
    assert events[0].stage == "retrieving"
    assert events[1].stage == "generating"
    assert "".join(e.delta or "" for e in events if e.event == "token") == "你好"


@pytest.mark.asyncio
async def test_answer_stream_no_evidence_only_retrieving_stage(
    conversation: Any,
    document_repo: _MemoryDocumentRepository,
) -> None:
    retrieval = RetrievalService(_FakeEmbedder(), _FakeVectorStore([]), default_top_k=3)
    llm = FakeLLM(tokens=["不应出现"])
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=llm,
        document_repo=document_repo,
        top_k=3,
        sse_stage_events_enabled=True,
    )
    session_id = conversation.create_session("im26-empty")
    conversation.update_session_title(session_id, "im26-empty", manual=True)

    events = await _collect_events(orchestrator.answer_stream(session_id, "无依据"))

    assert [e.event for e in events] == ["stage", "token", "citations", "done"]
    assert events[0].stage == "retrieving"
    assert events[1].delta == NO_EVIDENCE_MESSAGE
    assert llm.last_messages is None
