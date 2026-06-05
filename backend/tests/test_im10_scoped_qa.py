"""IM10: scoped QA/search filter by document ids and tags (offline)."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

from app.api.deps import get_rag_qa, get_search
from app.main import app
from app.orchestrators.rag_qa import RagQaOrchestrator, create_rag_qa_orchestrator
from app.orchestrators.search import create_search_orchestrator
from app.schemas.types import ScoredChunk
from app.services.retrieval import RetrievalService
from app.services.search_scope import (
    DefaultSearchScopeFilterBuilder,
    create_search_scope_filter_builder,
    normalize_scope_list,
)
from tests.test_m4_rag_qa import _MemoryDocumentRepository, _MemorySessionRepository
from tests.test_r1_search import _FakeDocumentRepo


def test_normalize_scope_list_dedupes_and_strips() -> None:
    assert normalize_scope_list([" a ", "a", "", "b"]) == ["a", "b"]
    assert normalize_scope_list(None) == []
    assert normalize_scope_list([]) == []


def test_filter_builder_document_ids_only() -> None:
    builder = DefaultSearchScopeFilterBuilder()
    assert builder.build_filter(["doc-1", "doc-2"], None) == {
        "document_ids": ["doc-1", "doc-2"],
    }


def test_filter_builder_tags_only() -> None:
    builder = DefaultSearchScopeFilterBuilder()
    assert builder.build_filter(None, ["finance", "hr"]) == {"tags": ["finance", "hr"]}


def test_filter_builder_combined_scope() -> None:
    builder = DefaultSearchScopeFilterBuilder()
    assert builder.build_filter(["doc-1"], ["tag-a"]) == {
        "document_ids": ["doc-1"],
        "tags": ["tag-a"],
    }


def test_filter_builder_empty_returns_none() -> None:
    builder = DefaultSearchScopeFilterBuilder()
    assert builder.build_filter(None, None) is None
    assert builder.build_filter([], ["  "]) is None


def test_create_search_scope_filter_builder_factory() -> None:
    builder = create_search_scope_filter_builder()
    assert isinstance(builder, DefaultSearchScopeFilterBuilder)


class _FilterTrackingVectorStore:
    def __init__(self) -> None:
        self.last_filter: dict[str, Any] | None = None

    def upsert(self, points: object) -> None:
        pass

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        _ = query_vector, top_k, sparse_vector
        self.last_filter = filter
        return [
            ScoredChunk(
                chunk_id="c1",
                document_id="doc-1",
                content="hit",
                score=0.9,
            )
        ]

    def delete_by_document(self, document_id: str) -> None:
        pass


class _FixedEmbedder:
    def embed_query(self, query: str) -> list[float]:
        _ = query
        return [1.0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] for _ in texts]


@pytest.fixture
def filter_store() -> _FilterTrackingVectorStore:
    return _FilterTrackingVectorStore()


@pytest.fixture
def retrieval_with_filter_store(
    filter_store: _FilterTrackingVectorStore,
) -> RetrievalService:
    return RetrievalService(_FixedEmbedder(), filter_store, default_top_k=3)


def test_retrieval_passes_structured_filter(
    retrieval_with_filter_store: RetrievalService,
    filter_store: _FilterTrackingVectorStore,
) -> None:
    scope_filter = {"document_ids": ["doc-1", "doc-2"], "tags": ["finance"]}
    retrieval_with_filter_store.retrieve("query", filter=scope_filter)
    assert filter_store.last_filter == scope_filter


def test_search_orchestrator_applies_scope_when_enabled(
    retrieval_with_filter_store: RetrievalService,
    filter_store: _FilterTrackingVectorStore,
) -> None:
    orchestrator = create_search_orchestrator(
        retrieval=retrieval_with_filter_store,
        document_repo=_FakeDocumentRepo(),  # type: ignore[arg-type]
        scoped_qa_enabled=True,
    )
    orchestrator.search("关键词", document_ids=["doc-1"], tags=["finance"])
    assert filter_store.last_filter == {
        "document_ids": ["doc-1"],
        "tags": ["finance"],
    }


def test_search_orchestrator_ignores_scope_when_disabled(
    retrieval_with_filter_store: RetrievalService,
    filter_store: _FilterTrackingVectorStore,
) -> None:
    orchestrator = create_search_orchestrator(
        retrieval=retrieval_with_filter_store,
        document_repo=_FakeDocumentRepo(),  # type: ignore[arg-type]
        scoped_qa_enabled=False,
    )
    orchestrator.search("关键词", document_ids=["doc-1"])
    assert filter_store.last_filter is None


class _TrackingRetrieval(RetrievalService):
    def __init__(self, store: _FilterTrackingVectorStore) -> None:
        super().__init__(_FixedEmbedder(), store, default_top_k=3)
        self.last_filter: dict[str, Any] | None = None

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        score_threshold: float | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        self.last_filter = filter
        return []


@pytest.mark.asyncio
async def test_rag_qa_passes_scope_filter_when_enabled() -> None:
    store = _FilterTrackingVectorStore()
    retrieval = _TrackingRetrieval(store)
    session_repo = _MemorySessionRepository()
    doc_repo = _MemoryDocumentRepository()
    conversation = __import__(
        "app.orchestrators.conversation",
        fromlist=["create_conversation_manager"],
    ).create_conversation_manager(session_repo=session_repo)
    session_id = session_repo.create_session("test")
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=__import__("tests.fakes", fromlist=["FakeLLM"]).FakeLLM(),  # type: ignore[arg-type]
        document_repo=doc_repo,
        scoped_qa_enabled=True,
    )

    events = [
        event
        async for event in orchestrator.answer_stream(
            session_id,
            "问题",
            document_ids=["doc-a"],
            tags=["tag-x"],
        )
    ]
    assert retrieval.last_filter == {"document_ids": ["doc-a"], "tags": ["tag-x"]}
    assert any(event.event == "token" for event in events)


@pytest.mark.asyncio
async def test_rag_qa_ignores_scope_when_disabled() -> None:
    store = _FilterTrackingVectorStore()
    retrieval = _TrackingRetrieval(store)
    session_repo = _MemorySessionRepository()
    doc_repo = _MemoryDocumentRepository()
    conversation = __import__(
        "app.orchestrators.conversation",
        fromlist=["create_conversation_manager"],
    ).create_conversation_manager(session_repo=session_repo)
    session_id = session_repo.create_session("test")
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=__import__("tests.fakes", fromlist=["FakeLLM"]).FakeLLM(),  # type: ignore[arg-type]
        document_repo=doc_repo,
        scoped_qa_enabled=False,
    )

    _ = [
        event
        async for event in orchestrator.answer_stream(
            session_id,
            "问题",
            document_ids=["doc-a"],
        )
    ]
    assert retrieval.last_filter is None


class _ScopedFakeRetrieval:
    def __init__(self) -> None:
        self.last_filter: dict[str, Any] | None = None

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        score_threshold: float | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        _ = query, top_k, score_threshold
        self.last_filter = filter
        return [
            ScoredChunk(
                chunk_id="c1",
                document_id="doc-1",
                content="片段",
                score=0.9,
            )
        ]


@pytest.mark.asyncio
async def test_post_search_api_passes_scope(client: AsyncClient) -> None:
    fake_retrieval = _ScopedFakeRetrieval()
    fake = create_search_orchestrator(
        retrieval=fake_retrieval,  # type: ignore[arg-type]
        document_repo=_FakeDocumentRepo(),  # type: ignore[arg-type]
        scoped_qa_enabled=True,
    )
    app.dependency_overrides[get_search] = lambda: fake
    try:
        resp = await client.post(
            "/api/search",
            json={
                "query": "测试",
                "document_ids": ["doc-1", "doc-2"],
                "tags": ["finance"],
            },
        )
        assert resp.status_code == 200
        assert fake_retrieval.last_filter == {
            "document_ids": ["doc-1", "doc-2"],
            "tags": ["finance"],
        }
    finally:
        app.dependency_overrides.pop(get_search, None)


@pytest.mark.asyncio
async def test_post_search_api_rejects_invalid_scope_type(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/search",
        json={"query": "测试", "document_ids": "doc-1"},
    )
    assert resp.status_code == 422


class _ScopedFakeRagQa(RagQaOrchestrator):
    def __init__(self) -> None:
        self.last_scope: tuple[list[str] | None, list[str] | None] | None = None

    async def answer_stream(  # type: ignore[override]
        self,
        session_id: str,
        question: str,
        *,
        document_ids: list[str] | None = None,
        tags: list[str] | None = None,
        kb_ids: list[str] | None = None,
    ):
        _ = session_id, question, kb_ids
        self.last_scope = (document_ids, tags)
        from app.schemas.types import QAEvent

        yield QAEvent(event="token", delta="ok")
        yield QAEvent(event="citations", citations=[])
        yield QAEvent(event="done", message_id="m1")


@pytest.mark.asyncio
async def test_post_chat_api_accepts_scope(client: AsyncClient) -> None:
    fake = _ScopedFakeRagQa()
    app.dependency_overrides[get_rag_qa] = lambda: fake
    try:
        resp = await client.post(
            "/api/chat",
            json={
                "session_id": "s1",
                "question": "你好",
                "document_ids": ["doc-1"],
                "tags": ["tag-a"],
            },
        )
        assert resp.status_code == 200
        assert fake.last_scope == (["doc-1"], ["tag-a"])
    finally:
        app.dependency_overrides.pop(get_rag_qa, None)
