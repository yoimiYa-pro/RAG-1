"""IM07: score threshold filtering and no-evidence short-circuit (offline)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.config import Settings, reset_settings
from app.dependencies import create_dependencies, reset_container
from app.orchestrators.conversation import create_conversation_manager
from app.orchestrators.rag_qa import (
    NO_EVIDENCE_MESSAGE,
    RagQaOrchestrator,
    create_rag_qa_orchestrator,
    effective_score_threshold,
)
from app.schemas.types import QAEvent, ScoredChunk, VectorPoint
from app.services.retrieval import RetrievalService
from tests.fakes import FakeLLM
from tests.test_m4_rag_qa import (
    _FakeEmbedder,
    _MemoryDocumentRepository,
    _MemorySessionRepository,
    _scored_chunk,
)


class _FakeVectorStore:
    def __init__(self, chunks: list[ScoredChunk]) -> None:
        self._chunks = chunks
        self.last_score_threshold: float | None = None

    def upsert(self, points: list[VectorPoint]) -> None:
        pass

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        return self._chunks[:top_k]

    def delete_by_document(self, document_id: str) -> None:
        pass


class _TrackingRetrieval(RetrievalService):
    """Record score_threshold passed from orchestrator."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.last_score_threshold: float | None = None

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        score_threshold: float | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        self.last_score_threshold = score_threshold
        return super().retrieve(
            query,
            top_k=top_k,
            score_threshold=score_threshold,
            filter=filter,
        )


async def _collect_events(stream: AsyncIterator[QAEvent]) -> list[QAEvent]:
    return [event async for event in stream]


@pytest.fixture
def conversation() -> Any:
    return create_conversation_manager(_MemorySessionRepository())


@pytest.fixture
def document_repo() -> _MemoryDocumentRepository:
    return _MemoryDocumentRepository()


def test_effective_score_threshold_zero_is_off() -> None:
    assert effective_score_threshold(0.0) is None
    assert effective_score_threshold(-0.1) is None
    assert effective_score_threshold(0.5) == 0.5


@pytest.mark.asyncio
async def test_answer_stream_empty_retrieval_short_circuits_without_llm(
    conversation: Any,
    document_repo: _MemoryDocumentRepository,
) -> None:
    retrieval = RetrievalService(_FakeEmbedder(), _FakeVectorStore([]), default_top_k=3)
    llm = FakeLLM(tokens=["不应", "出现"])
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=llm,
        document_repo=document_repo,
        top_k=3,
        score_threshold=0.0,
    )
    session_id = conversation.create_session("im07-empty")
    conversation.update_session_title(session_id, "im07-empty", manual=True)

    events = await _collect_events(orchestrator.answer_stream(session_id, "无依据问题"))

    assert [e.event for e in events] == ["token", "citations", "done"]
    assert events[0].delta == NO_EVIDENCE_MESSAGE
    assert events[1].citations == []
    assert events[2].message_id is not None
    assert llm.last_messages is None

    messages = conversation.get_history(session_id)
    assert len(messages) == 2
    assert messages[0].role == "user"
    assert messages[0].content == "无依据问题"
    assert messages[1].role == "assistant"
    assert messages[1].content == NO_EVIDENCE_MESSAGE
    assert messages[1].citations == []


@pytest.mark.asyncio
async def test_answer_stream_all_below_threshold_short_circuits(
    conversation: Any,
    document_repo: _MemoryDocumentRepository,
) -> None:
    low_chunks = [
        ScoredChunk(
            chunk_id="c1",
            document_id="doc-1",
            content="低分1",
            score=0.2,
            filename="a.pdf",
        ),
        ScoredChunk(
            chunk_id="c2",
            document_id="doc-1",
            content="低分2",
            score=0.3,
            filename="a.pdf",
        ),
    ]
    retrieval = RetrievalService(
        _FakeEmbedder(),
        _FakeVectorStore(low_chunks),
        default_top_k=5,
    )
    llm = FakeLLM()
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=llm,
        document_repo=document_repo,
        top_k=5,
        score_threshold=0.9,
    )
    session_id = conversation.create_session("im07-low")
    conversation.update_session_title(session_id, "im07-low", manual=True)

    events = await _collect_events(orchestrator.answer_stream(session_id, "低分问题"))

    assert events[0].delta == NO_EVIDENCE_MESSAGE
    assert events[1].citations == []
    assert llm.last_messages is None


@pytest.mark.asyncio
async def test_answer_stream_score_threshold_zero_preserves_llm_flow(
    conversation: Any,
    document_repo: _MemoryDocumentRepository,
) -> None:
    chunks = [
        ScoredChunk(
            chunk_id="c1",
            document_id="doc-1",
            content="低分但阈值关",
            score=0.1,
            filename="a.pdf",
        ),
    ]
    retrieval = RetrievalService(_FakeEmbedder(), _FakeVectorStore(chunks), default_top_k=3)
    llm = FakeLLM(tokens=["正", "常"])
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=llm,
        document_repo=document_repo,
        score_threshold=0.0,
    )
    session_id = conversation.create_session("im07-regression")
    conversation.update_session_title(session_id, "im07-regression", manual=True)

    events = await _collect_events(orchestrator.answer_stream(session_id, "回归问题"))

    assert [e.event for e in events] == ["token", "token", "citations", "done"]
    assert llm.last_messages is not None
    assert "参考片段" in llm.last_messages[-1].content


@pytest.mark.asyncio
async def test_answer_stream_passes_resolved_threshold_to_retrieval(
    conversation: Any,
    document_repo: _MemoryDocumentRepository,
) -> None:
    chunks = [
        ScoredChunk(
            chunk_id="c1",
            document_id="doc-1",
            content="高分",
            score=0.95,
            filename="a.pdf",
        ),
    ]
    tracking = _TrackingRetrieval(
        _FakeEmbedder(),
        _FakeVectorStore(chunks),
        default_top_k=3,
    )
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=tracking,
        llm_client=FakeLLM(tokens=["x"]),
        document_repo=document_repo,
        score_threshold=0.6,
    )
    session_id = conversation.create_session("im07-pass")
    conversation.update_session_title(session_id, "im07-pass", manual=True)

    await _collect_events(orchestrator.answer_stream(session_id, "传阈值"))

    assert tracking.last_score_threshold == 0.6


@pytest.mark.asyncio
async def test_answer_stream_score_threshold_zero_passes_none_to_retrieval(
    conversation: Any,
    document_repo: _MemoryDocumentRepository,
) -> None:
    tracking = _TrackingRetrieval(
        _FakeEmbedder(),
        _FakeVectorStore([_scored_chunk("c1")]),
        default_top_k=3,
    )
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=tracking,
        llm_client=FakeLLM(tokens=["x"]),
        document_repo=document_repo,
        score_threshold=0.0,
    )
    session_id = conversation.create_session("im07-off")
    conversation.update_session_title(session_id, "im07-off", manual=True)

    await _collect_events(orchestrator.answer_stream(session_id, "关阈值"))

    assert tracking.last_score_threshold is None


def test_settings_score_threshold_default() -> None:
    settings = Settings(_env_file=())
    assert settings.score_threshold == 0.0


def test_di_wires_score_threshold_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_container()
    reset_settings()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    monkeypatch.setenv("SCORE_THRESHOLD", "0.75")
    reset_settings()
    deps = create_dependencies()
    assert deps.rag_qa is not None
    assert isinstance(deps.rag_qa, RagQaOrchestrator)
    assert deps.rag_qa._score_threshold == 0.75  # noqa: SLF001
    reset_container()
    reset_settings()
