"""IM09: query rewrite, multi-query retrieval, and RRF fusion (offline)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.config import get_settings, reset_settings
from app.dependencies import create_dependencies, reset_container
from app.orchestrators.conversation import create_conversation_manager
from app.orchestrators.rag_qa import RagQaOrchestrator, create_rag_qa_orchestrator
from app.schemas.types import QAEvent, ScoredChunk, VectorPoint
from app.services.multi_query_fusion import dedupe_queries, reciprocal_rank_fusion
from app.services.query_rewriter import LlmQueryRewriter
from app.services.retrieval import RetrievalService
from tests.fakes import FakeLLM
from tests.test_m4_rag_qa import (
    _MemoryDocumentRepository,
    _MemorySessionRepository,
)


def _chunk(
    chunk_id: str,
    document_id: str,
    content: str,
    *,
    score: float = 0.9,
) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        document_id=document_id,
        content=content,
        score=score,
    )


class FakeQueryRewriter:
    """Deterministic query expansion for offline tests."""

    def __init__(self, extra: list[str] | None = None) -> None:
        self.extra = extra if extra is not None else ["改写查询A", "改写查询B"]
        self.last_query: str | None = None
        self.call_count = 0

    async def expand_queries(self, query: str) -> list[str]:
        self.last_query = query
        self.call_count += 1
        return [query.strip(), *self.extra]


class _QueryAwareVectorStore:
    """Return different chunks per query string for fusion tests."""

    def __init__(self) -> None:
        self.search_calls: list[str] = []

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
        _ = query_vector, filter, sparse_vector
        q = str(query_vector[0]) if query_vector else ""
        self.search_calls.append(q)
        if q == "1.0":
            return [
                _chunk("c1", "doc1", "chunk one", score=0.9),
                _chunk("c2", "doc1", "chunk two", score=0.8),
            ][:top_k]
        if q == "2.0":
            return [
                _chunk("c2", "doc1", "chunk two alt", score=0.85),
                _chunk("c3", "doc1", "chunk three", score=0.7),
            ][:top_k]
        return [_chunk("c9", "doc1", "other", score=0.5)][:top_k]

    def delete_by_document(self, document_id: str) -> None:
        pass


class _FixedEmbedder:
    def embed_query(self, query: str) -> list[float]:
        if query == "原始问题":
            return [1.0]
        if query in ("改写查询A", "改写查询B"):
            return [2.0]
        return [3.0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] for _ in texts]


class _TrackingFusedRetrieval(RetrievalService):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fused_calls: list[list[str]] = []

    def retrieve_fused(
        self,
        queries: list[str],
        top_k: int | None = None,
        *,
        rerank_query: str | None = None,
        score_threshold: float | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        self.fused_calls.append(list(queries))
        return super().retrieve_fused(
            queries,
            top_k=top_k,
            rerank_query=rerank_query,
            score_threshold=score_threshold,
            filter=filter,
        )


def test_reciprocal_rank_fusion_dedupes_and_orders() -> None:
    list_a = [
        _chunk("c1", "d", "a", score=0.9),
        _chunk("c2", "d", "b", score=0.8),
    ]
    list_b = [
        _chunk("c2", "d", "b2", score=0.85),
        _chunk("c3", "d", "c", score=0.7),
    ]
    fused = reciprocal_rank_fusion([list_a, list_b])
    assert [c.chunk_id for c in fused] == ["c2", "c1", "c3"]
    assert fused[0].score > fused[1].score


def test_dedupe_queries_preserves_order() -> None:
    assert dedupe_queries(["问", "问", "  ", "改", "改"]) == ["问", "改"]


def test_retrieve_fused_merges_multi_query() -> None:
    store = _QueryAwareVectorStore()
    retrieval = RetrievalService(_FixedEmbedder(), store, default_top_k=5)
    chunks = retrieval.retrieve_fused(
        ["原始问题", "改写查询A"],
        rerank_query="原始问题",
    )
    assert len(chunks) == 3
    assert {c.chunk_id for c in chunks} == {"c1", "c2", "c3"}
    assert len(store.search_calls) == 2


def test_retrieve_single_query_same_as_before() -> None:
    store = _QueryAwareVectorStore()
    retrieval = RetrievalService(_FixedEmbedder(), store, default_top_k=2)
    one = retrieval.retrieve("原始问题", top_k=2)
    fused = retrieval.retrieve_fused(["原始问题"], top_k=2, rerank_query="原始问题")
    assert [c.chunk_id for c in one] == [c.chunk_id for c in fused]


@pytest.mark.asyncio
async def test_llm_query_rewriter_multi_query_parses_lines() -> None:
    llm = FakeLLM()
    llm._tokens = []

    async def chat(messages: list[Any]) -> str:
        llm.last_messages = messages
        if "检索查询改写" in messages[0].content:
            return "层次分析法定义\nAHP 步骤说明"
        return "假设段落内容"

    llm.chat = chat  # type: ignore[method-assign]
    rewriter = LlmQueryRewriter(llm, mode="multi_query", max_queries=2)
    queries = await rewriter.expand_queries("什么是 AHP")
    assert queries[0] == "什么是 AHP"
    assert len(queries) == 3


@pytest.mark.asyncio
async def test_llm_query_rewriter_failure_falls_back_to_original() -> None:
    class _FailLLM(FakeLLM):
        async def chat(self, messages: list[Any]) -> str:
            raise RuntimeError("llm down")

    rewriter = LlmQueryRewriter(_FailLLM(), mode="both", max_queries=2)
    queries = await rewriter.expand_queries("问题")
    assert queries == ["问题"]


async def _collect_events(stream: AsyncIterator[QAEvent]) -> list[QAEvent]:
    return [event async for event in stream]


@pytest.fixture
def rag_with_rewrite() -> tuple[RagQaOrchestrator, FakeQueryRewriter, _TrackingFusedRetrieval]:
    session_repo = _MemorySessionRepository()
    doc_repo = _MemoryDocumentRepository()
    conversation = create_conversation_manager(session_repo=session_repo)
    store = _QueryAwareVectorStore()
    retrieval = _TrackingFusedRetrieval(_FixedEmbedder(), store, default_top_k=3)
    rewriter = FakeQueryRewriter()
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=FakeLLM(),
        document_repo=doc_repo,
        top_k=3,
        query_rewrite_enabled=True,
        query_rewriter=rewriter,
    )
    return orchestrator, rewriter, retrieval


@pytest.mark.asyncio
async def test_answer_stream_uses_fused_retrieval_when_enabled(
    rag_with_rewrite: tuple[RagQaOrchestrator, FakeQueryRewriter, _TrackingFusedRetrieval],
) -> None:
    orchestrator, rewriter, retrieval = rag_with_rewrite
    session_id = orchestrator._conversation.create_session("im09")
    events = await _collect_events(
        orchestrator.answer_stream(session_id, "原始问题"),
    )
    assert rewriter.call_count == 1
    assert len(retrieval.fused_calls) == 1
    assert retrieval.fused_calls[0][0] == "原始问题"
    assert "改写查询A" in retrieval.fused_calls[0]
    assert any(e.event == "token" for e in events)


@pytest.mark.asyncio
async def test_answer_stream_disabled_skips_rewriter(
    rag_with_rewrite: tuple[RagQaOrchestrator, FakeQueryRewriter, _TrackingFusedRetrieval],
) -> None:
    orchestrator, rewriter, retrieval = rag_with_rewrite
    orchestrator._query_rewrite_enabled = False
    session_id = orchestrator._conversation.create_session("im09-off")
    await _collect_events(orchestrator.answer_stream(session_id, "原始问题"))
    assert rewriter.call_count == 0
    assert len(retrieval.fused_calls) == 1
    assert retrieval.fused_calls[0] == ["原始问题"]


def test_dependencies_query_rewrite_default_off() -> None:
    reset_settings()
    reset_container()
    get_settings.cache_clear()
    deps = create_dependencies()
    assert deps.rag_qa is not None
    assert deps.rag_qa._query_rewrite_enabled is False
    assert deps.rag_qa._query_rewriter is None


def test_dependencies_wires_rewriter_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_settings()
    reset_container()
    monkeypatch.setenv("QUERY_REWRITE_ENABLED", "true")
    monkeypatch.setenv("QUERY_REWRITE_MODE", "hyde")
    get_settings.cache_clear()
    deps = create_dependencies()
    assert deps.rag_qa is not None
    assert deps.rag_qa._query_rewrite_enabled is True
    assert deps.rag_qa._query_rewriter is not None
