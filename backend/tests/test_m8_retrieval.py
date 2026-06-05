"""M8 retrieval service tests (offline fakes)."""

from __future__ import annotations

from typing import Any

import pytest

from app.config import reset_settings
from app.dependencies import create_dependencies, reset_container
from app.interfaces.reranker import IReranker
from app.schemas.types import ScoredChunk, VectorPoint
from app.services.retrieval import RetrievalService, create_retrieval_service

FIXED_QUERY_VECTOR = [1.0, 0.0, 0.0, 0.0]


class _FakeEmbedder:
    def __init__(self) -> None:
        self.last_query: str | None = None

    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(i)] * 4 for i, _ in enumerate(texts)]

    def embed_query(self, text: str) -> list[float]:
        self.last_query = text
        return list(FIXED_QUERY_VECTOR)


class _FakeVectorStore:
    def __init__(self, chunks: list[ScoredChunk]) -> None:
        self._chunks = chunks
        self.last_query_vector: list[float] | None = None
        self.last_top_k: int | None = None
        self.last_filter: dict[str, Any] | None = None
        self.last_sparse_vector: dict[int, float] | None = None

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
        self.last_query_vector = query_vector
        self.last_top_k = top_k
        self.last_filter = filter
        self.last_sparse_vector = sparse_vector
        return self._chunks[:top_k]

    def delete_by_document(self, document_id: str) -> None:
        pass


class _FakeReranker:
    def __init__(self) -> None:
        self.last_query: str | None = None
        self.last_chunks: list[ScoredChunk] | None = None

    def rerank(self, query: str, chunks: list[ScoredChunk]) -> list[ScoredChunk]:
        self.last_query = query
        self.last_chunks = list(chunks)
        return [
            chunk.model_copy(update={"rerank_score": float(len(chunks) - i)})
            for i, chunk in enumerate(reversed(chunks))
        ]


def _chunk(chunk_id: str, score: float) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        document_id="doc-1",
        content=f"content-{chunk_id}",
        score=score,
    )


@pytest.fixture
def preset_chunks() -> list[ScoredChunk]:
    return [_chunk("c1", 0.9), _chunk("c2", 0.7), _chunk("c3", 0.5)]


@pytest.fixture
def fake_embedder() -> _FakeEmbedder:
    return _FakeEmbedder()


@pytest.fixture
def fake_store(preset_chunks: list[ScoredChunk]) -> _FakeVectorStore:
    return _FakeVectorStore(preset_chunks)


@pytest.fixture
def service(fake_embedder: _FakeEmbedder, fake_store: _FakeVectorStore) -> RetrievalService:
    return RetrievalService(fake_embedder, fake_store, default_top_k=5)


def test_retrieve_embeds_query_and_searches(
    service: RetrievalService,
    fake_embedder: _FakeEmbedder,
    fake_store: _FakeVectorStore,
) -> None:
    result = service.retrieve("what is RAG?", top_k=3)
    assert fake_embedder.last_query == "what is RAG?"
    assert fake_store.last_query_vector == FIXED_QUERY_VECTOR
    assert fake_store.last_top_k == 3
    assert len(result) == 3
    assert [c.chunk_id for c in result] == ["c1", "c2", "c3"]


def test_retrieve_default_top_k(service: RetrievalService, fake_store: _FakeVectorStore) -> None:
    service.retrieve("q")
    assert fake_store.last_top_k == 5


def test_retrieve_custom_default_top_k(
    fake_embedder: _FakeEmbedder,
    fake_store: _FakeVectorStore,
) -> None:
    svc = RetrievalService(fake_embedder, fake_store, default_top_k=2)
    svc.retrieve("q")
    assert fake_store.last_top_k == 2


def test_retrieve_preserves_store_order(
    service: RetrievalService,
    preset_chunks: list[ScoredChunk],
) -> None:
    result = service.retrieve("q", top_k=3)
    assert [c.score for c in result] == [c.score for c in preset_chunks]


def test_retrieve_score_threshold_filters(
    service: RetrievalService,
) -> None:
    result = service.retrieve("q", top_k=3, score_threshold=0.6)
    assert [c.chunk_id for c in result] == ["c1", "c2"]


def test_retrieve_score_threshold_keeps_equal(
    service: RetrievalService,
) -> None:
    result = service.retrieve("q", top_k=3, score_threshold=0.7)
    assert [c.chunk_id for c in result] == ["c1", "c2"]


def test_retrieve_passes_filter(
    service: RetrievalService,
    fake_store: _FakeVectorStore,
) -> None:
    flt = {"document_id": "doc-1"}
    service.retrieve("q", top_k=2, filter=flt)
    assert fake_store.last_filter == flt


def test_reranker_extension_reorders(
    fake_embedder: _FakeEmbedder,
    fake_store: _FakeVectorStore,
    preset_chunks: list[ScoredChunk],
) -> None:
    reranker = _FakeReranker()
    svc = RetrievalService(
        fake_embedder,
        fake_store,
        default_top_k=3,
        candidate_k=10,
        reranker=reranker,
    )
    result = svc.retrieve("my query", top_k=3)
    assert reranker.last_query == "my query"
    assert reranker.last_chunks == preset_chunks
    assert fake_store.last_top_k == 10
    assert [c.chunk_id for c in result] == ["c3", "c2", "c1"]
    assert all(c.rerank_score is not None for c in result)


def test_reranker_property_none_by_default(service: RetrievalService) -> None:
    assert service.reranker is None


def test_create_retrieval_service_factory(
    fake_embedder: _FakeEmbedder,
    fake_store: _FakeVectorStore,
) -> None:
    svc = create_retrieval_service(fake_embedder, fake_store, default_top_k=4)
    assert isinstance(svc, RetrievalService)
    svc.retrieve("q")
    assert fake_store.last_top_k == 4


def test_runtime_checkable_reranker() -> None:
    assert isinstance(_FakeReranker(), IReranker)


def test_di_wires_retrieval_service() -> None:
    reset_container()
    reset_settings()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.retrieval is not None
    assert isinstance(deps.retrieval, RetrievalService)
    reset_container()
    monkeypatch.undo()
