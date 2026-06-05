"""Retrieval service: embed query and search vector store (M8, IM06, IM09)."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any

from app.interfaces import IEmbedder, IVectorStore
from app.interfaces.reranker import IReranker
from app.schemas.types import ScoredChunk
from app.services.metrics import CallMetric, elapsed_ms, safe_record
from app.services.multi_query_fusion import reciprocal_rank_fusion

if TYPE_CHECKING:
    from app.interfaces.metrics_sink import IMetricsSink

logger = logging.getLogger(__name__)


class RetrievalService:
    """Orchestrates query embedding and vector similarity search."""

    def __init__(
        self,
        embedder: IEmbedder,
        vector_store: IVectorStore,
        *,
        default_top_k: int = 5,
        candidate_k: int = 20,
        reranker: IReranker | None = None,
        hybrid_search_enabled: bool = False,
        metrics_sink: IMetricsSink | None = None,
    ) -> None:
        self._embedder = embedder
        self._vector_store = vector_store
        self._default_top_k = default_top_k
        self._candidate_k = candidate_k
        self._reranker = reranker
        self._hybrid_search_enabled = hybrid_search_enabled
        self._metrics_sink = metrics_sink

    @property
    def reranker(self) -> IReranker | None:
        """Optional reranker extension (MVP: None)."""
        return self._reranker

    def _embed_sparse_if_available(self, query: str) -> dict[int, float] | None:
        embed_sparse = getattr(self._embedder, "embed_sparse", None)
        if embed_sparse is None:
            return None
        sparse: object = embed_sparse(query)
        if not isinstance(sparse, dict) or not sparse:
            return None
        return {int(k): float(v) for k, v in sparse.items()}

    def _vector_search(
        self,
        query: str,
        limit: int,
        *,
        filter: dict[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        query_vector = self._embedder.embed_query(query)
        sparse_vector: dict[int, float] | None = None
        if self._hybrid_search_enabled:
            sparse_vector = self._embed_sparse_if_available(query)
            if sparse_vector is None:
                logger.debug("hybrid_search_enabled but embedder has no embed_sparse; dense-only")
        return self._vector_store.search(
            query_vector,
            limit,
            filter=filter,
            sparse_vector=sparse_vector,
        )

    def _finalize_chunks(
        self,
        chunks: list[ScoredChunk],
        *,
        query: str,
        top_k: int,
        score_threshold: float | None,
    ) -> list[ScoredChunk]:
        if self._reranker is not None:
            chunks = self._reranker.rerank(query, chunks)[:top_k]
        else:
            chunks = chunks[:top_k]
        if score_threshold is not None and score_threshold > 0:
            chunks = [
                c
                for c in chunks
                if (c.rerank_score if c.rerank_score is not None else c.score) >= score_threshold
            ]
        return chunks[:top_k]

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        score_threshold: float | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        """Embed the query, search the vector store, optionally rerank and filter."""
        return self.retrieve_fused(
            [query],
            top_k=top_k,
            rerank_query=query,
            score_threshold=score_threshold,
            filter=filter,
        )

    def retrieve_fused(
        self,
        queries: list[str],
        top_k: int | None = None,
        *,
        rerank_query: str | None = None,
        score_threshold: float | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        """Multi-query retrieval with RRF fusion, then optional rerank and threshold."""
        track_metrics = self._metrics_sink is not None
        started = time.perf_counter() if track_metrics else 0.0
        k = top_k if top_k is not None else self._default_top_k
        non_empty = [q.strip() for q in queries if q.strip()]
        if not non_empty:
            return []

        rerank_q = (rerank_query or non_empty[0]).strip()
        candidate_k = self._candidate_k if self._reranker is not None else k

        if len(non_empty) == 1:
            chunks = self._vector_search(non_empty[0], candidate_k, filter=filter)
            result = self._finalize_chunks(
                chunks,
                query=rerank_q,
                top_k=k,
                score_threshold=score_threshold,
            )
        else:
            ranked_lists = [self._vector_search(q, candidate_k, filter=filter) for q in non_empty]
            fused = reciprocal_rank_fusion(ranked_lists)
            result = self._finalize_chunks(
                fused,
                query=rerank_q,
                top_k=k,
                score_threshold=score_threshold,
            )

        if track_metrics:
            safe_record(
                self._metrics_sink,
                CallMetric(
                    op="retrieve",
                    duration_ms=elapsed_ms(started),
                    hit_count=len(result),
                ),
            )
        return result


def create_retrieval_service(
    embedder: IEmbedder,
    vector_store: IVectorStore,
    *,
    default_top_k: int = 5,
    candidate_k: int = 20,
    reranker: IReranker | None = None,
    hybrid_search_enabled: bool = False,
    metrics_sink: IMetricsSink | None = None,
) -> RetrievalService:
    """Build a retrieval service with injectable dependencies."""
    return RetrievalService(
        embedder=embedder,
        vector_store=vector_store,
        default_top_k=default_top_k,
        candidate_k=candidate_k,
        reranker=reranker,
        hybrid_search_enabled=hybrid_search_enabled,
        metrics_sink=metrics_sink,
    )
