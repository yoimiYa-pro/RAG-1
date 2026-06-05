"""IM06 rerank + hybrid retrieval tests (offline fakes)."""

from __future__ import annotations

from typing import Any

import pytest

from app.config import reset_settings
from app.dependencies import create_dependencies, reset_container
from app.schemas.types import ScoredChunk, VectorPoint
from app.services.embedding_bge import BgeEmbedder, MockBgeBackend
from app.services.reranker_bge import (
    BgeReranker,
    MockRerankBackend,
    create_bge_reranker,
    reset_bge_reranker_cache,
)
from app.services.retrieval import RetrievalService

FIXED_QUERY_VECTOR = [1.0, 0.0, 0.0, 0.0]


class _FakeEmbedder:
    def __init__(self, *, with_sparse: bool = False) -> None:
        self.last_query: str | None = None
        self._with_sparse = with_sparse

    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(i)] * 4 for i, _ in enumerate(texts)]

    def embed_query(self, text: str) -> list[float]:
        self.last_query = text
        return list(FIXED_QUERY_VECTOR)

    def embed_sparse(self, text: str) -> dict[int, float]:
        return {hash(text) % 1000: 1.0, (hash(text) + 1) % 1000: 0.5}


class _FakeVectorStore:
    def __init__(self, chunks: list[ScoredChunk]) -> None:
        self._chunks = chunks
        self.last_top_k: int | None = None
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
        del query_vector, filter
        self.last_top_k = top_k
        self.last_sparse_vector = sparse_vector
        return self._chunks[:top_k]

    def delete_by_document(self, document_id: str) -> None:
        del document_id


class _OrderReranker:
    """Returns chunks in fixed preset order with descending rerank_score."""

    def __init__(self, order: list[str]) -> None:
        self._order = order

    def rerank(self, query: str, chunks: list[ScoredChunk]) -> list[ScoredChunk]:
        del query
        by_id = {c.chunk_id: c for c in chunks}
        return [
            by_id[cid].model_copy(update={"rerank_score": float(len(self._order) - i)})
            for i, cid in enumerate(self._order)
            if cid in by_id
        ]


def _chunk(chunk_id: str, score: float) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        document_id="doc-1",
        content=f"body-{chunk_id}",
        score=score,
    )


@pytest.fixture
def six_chunks() -> list[ScoredChunk]:
    return [_chunk(f"c{i}", 1.0 - i * 0.1) for i in range(1, 7)]


def test_reranker_none_uses_top_k_for_search(six_chunks: list[ScoredChunk]) -> None:
    store = _FakeVectorStore(six_chunks)
    svc = RetrievalService(_FakeEmbedder(), store, default_top_k=5)
    result = svc.retrieve("q", top_k=3)
    assert store.last_top_k == 3
    assert len(result) == 3
    assert result[0].rerank_score is None


def test_reranker_uses_candidate_k_then_truncates(six_chunks: list[ScoredChunk]) -> None:
    store = _FakeVectorStore(six_chunks)
    reranker = _OrderReranker(["c6", "c5", "c4", "c3", "c2", "c1"])
    svc = RetrievalService(
        _FakeEmbedder(),
        store,
        default_top_k=5,
        candidate_k=20,
        reranker=reranker,
    )
    result = svc.retrieve("q", top_k=3)
    assert store.last_top_k == 20
    assert [c.chunk_id for c in result] == ["c6", "c5", "c4"]
    assert all(c.rerank_score is not None for c in result)


def test_score_threshold_uses_rerank_score_after_rerank(six_chunks: list[ScoredChunk]) -> None:
    store = _FakeVectorStore(six_chunks)
    reranker = _OrderReranker(["c3", "c2", "c1"])
    svc = RetrievalService(
        _FakeEmbedder(),
        store,
        candidate_k=6,
        reranker=reranker,
    )
    result = svc.retrieve("q", top_k=5, score_threshold=2.5)
    assert [c.chunk_id for c in result] == ["c3"]


def test_hybrid_off_does_not_pass_sparse(six_chunks: list[ScoredChunk]) -> None:
    store = _FakeVectorStore(six_chunks)
    embedder = _FakeEmbedder(with_sparse=True)
    svc = RetrievalService(
        embedder,
        store,
        hybrid_search_enabled=False,
    )
    svc.retrieve("q")
    assert store.last_sparse_vector is None


def test_hybrid_on_passes_sparse_when_embedder_supports(six_chunks: list[ScoredChunk]) -> None:
    store = _FakeVectorStore(six_chunks)
    embedder = _FakeEmbedder(with_sparse=True)
    svc = RetrievalService(
        embedder,
        store,
        hybrid_search_enabled=True,
    )
    svc.retrieve("q", top_k=2)
    assert store.last_sparse_vector is not None


def test_bge_reranker_mock_writes_scores() -> None:
    reranker = BgeReranker(MockRerankBackend())
    chunks = [_chunk("a", 0.9), _chunk("b", 0.8)]
    ranked = reranker.rerank("query", chunks)
    assert len(ranked) == 2
    assert all(c.rerank_score is not None for c in ranked)
    scores = [c.rerank_score for c in ranked]
    assert scores == sorted(scores, reverse=True)


def test_create_bge_reranker_mock() -> None:
    reset_bge_reranker_cache()
    r1 = create_bge_reranker(model_path="any", use_mock=True)
    r2 = create_bge_reranker(model_path="any", use_mock=True)
    assert r1 is r2
    reset_bge_reranker_cache()


def test_di_rerank_disabled_by_default() -> None:
    reset_container()
    reset_settings()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.retrieval is not None
    assert deps.retrieval.reranker is None
    reset_container()
    monkeypatch.undo()


def test_di_wires_reranker_when_enabled() -> None:
    reset_container()
    reset_settings()
    reset_bge_reranker_cache()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    monkeypatch.setenv("RERANK_ENABLED", "true")
    monkeypatch.setenv("RERANK_USE_MOCK", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.retrieval is not None
    assert deps.retrieval.reranker is not None
    assert isinstance(deps.retrieval.reranker, BgeReranker)
    reset_container()
    reset_bge_reranker_cache()
    monkeypatch.undo()


def test_di_rerank_load_failure_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_container()
    reset_settings()
    reset_bge_reranker_cache()

    def _boom(**_kwargs: object) -> BgeReranker:
        msg = "load failed"
        raise RuntimeError(msg)

    monkeypatch.setenv("RERANK_ENABLED", "true")
    monkeypatch.setattr("app.dependencies.create_bge_reranker", _boom)
    reset_settings()
    deps = create_dependencies()
    assert deps.retrieval is not None
    assert deps.retrieval.reranker is None
    reset_container()
    reset_bge_reranker_cache()


def test_bge_embedder_embed_sparse() -> None:
    embedder = BgeEmbedder(MockBgeBackend(dim=8))
    sparse = embedder.embed_sparse("hello")
    assert sparse
    assert all(isinstance(k, int) and isinstance(v, float) for k, v in sparse.items())


@pytest.mark.integration
def test_bge_reranker_real_model() -> None:
    """Requires sentence-transformers and model download."""
    reset_bge_reranker_cache()
    reranker = create_bge_reranker(
        model_path="BAAI/bge-reranker-v2-m3",
        use_mock=False,
    )
    chunks = [_chunk("a", 0.5), _chunk("b", 0.5)]
    ranked = reranker.rerank("什么是 RAG？", chunks)
    assert len(ranked) == 2
    assert ranked[0].rerank_score is not None
    reset_bge_reranker_cache()
