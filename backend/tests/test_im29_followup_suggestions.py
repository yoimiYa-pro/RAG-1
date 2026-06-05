"""IM29: follow-up question suggestions on done event (offline)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient

from app.api.sse import format_sse_event
from app.orchestrators.conversation import create_conversation_manager
from app.orchestrators.rag_qa import create_rag_qa_orchestrator
from app.schemas.types import ChunkRecord, DocumentMeta, QAEvent
from app.services.followup_suggestions import (
    LlmFollowupSuggestionGenerator,
    create_followup_suggestion_generator,
)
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


class _FailingFollowupGenerator:
    async def generate(
        self,
        *,
        question: str,
        answer: str,
        chunks: list[Any],
    ) -> list[str]:
        _ = question, answer, chunks
        raise RuntimeError("followup failed")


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


@pytest.mark.asyncio
async def test_feature_flags_default_followup_off(client: AsyncClient) -> None:
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    assert response.json()["followup_suggestions_enabled"] is False


def test_format_sse_event_done_includes_followup_suggestions() -> None:
    frame = format_sse_event(
        QAEvent(
            event="done",
            message_id="m1",
            session_title="会话",
            followup_suggestions=["问一", "问二", "问三"],
        )
    )
    assert "event: done\n" in frame
    assert '"followup_suggestions"' in frame
    assert '"问一"' in frame


@pytest.mark.asyncio
async def test_llm_followup_generator_parses_three_lines() -> None:
    llm = FakeLLM()
    generator = LlmFollowupSuggestionGenerator(llm)
    chunk = _scored_chunk("chunk-1", content="片段")
    result = await generator.generate(
        question="什么是 AHP？",
        answer="层次分析法是一种决策方法。",
        chunks=[chunk],
    )
    assert result == ["延伸问题一", "延伸问题二", "延伸问题三"]
    assert llm.last_messages is not None
    assert "追问建议" in llm.last_messages[0].content


@pytest.mark.asyncio
async def test_answer_stream_default_off_no_followup_on_done(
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
        followup_suggestions_enabled=False,
    )
    session_id = conversation.create_session("im29-off")
    events = await _collect_events(orchestrator.answer_stream(session_id, "问题"))
    done = events[-1]
    assert done.event == "done"
    assert done.followup_suggestions is None


@pytest.mark.asyncio
async def test_answer_stream_enabled_emits_three_suggestions_on_done(
    conversation: Any,
    document_repo: _MemoryDocumentRepository,
) -> None:
    chunk = _scored_chunk("chunk-1", content="依据片段")
    retrieval = RetrievalService(_FakeEmbedder(), _FakeVectorStore([chunk]), default_top_k=3)
    llm = FakeLLM(tokens=["答"])
    followup = create_followup_suggestion_generator(llm)
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=llm,
        document_repo=document_repo,
        top_k=3,
        followup_suggestions_enabled=True,
        followup_generator=followup,
    )
    session_id = conversation.create_session("im29-on")
    events = await _collect_events(orchestrator.answer_stream(session_id, "问题"))
    done = events[-1]
    assert done.event == "done"
    assert done.followup_suggestions == ["延伸问题一", "延伸问题二", "延伸问题三"]


@pytest.mark.asyncio
async def test_answer_stream_followup_failure_degrades_to_no_suggestions(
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
        followup_suggestions_enabled=True,
        followup_generator=_FailingFollowupGenerator(),
    )
    session_id = conversation.create_session("im29-fail")
    events = await _collect_events(orchestrator.answer_stream(session_id, "问题"))
    done = events[-1]
    assert done.event == "done"
    assert done.followup_suggestions is None
