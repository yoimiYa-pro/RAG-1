"""Reciprocal rank fusion for multi-query retrieval (IM09)."""

from __future__ import annotations

from app.schemas.types import ScoredChunk

DEFAULT_RRF_K = 60


def reciprocal_rank_fusion(
    ranked_lists: list[list[ScoredChunk]],
    *,
    rrf_k: int = DEFAULT_RRF_K,
) -> list[ScoredChunk]:
    """Merge ranked chunk lists by RRF score; dedupe by chunk_id."""
    if not ranked_lists:
        return []
    if len(ranked_lists) == 1:
        return list(ranked_lists[0])

    scores: dict[str, float] = {}
    best_chunk: dict[str, ScoredChunk] = {}
    for ranked in ranked_lists:
        for rank, chunk in enumerate(ranked, start=1):
            chunk_id = chunk.chunk_id
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (rrf_k + rank)
            existing = best_chunk.get(chunk_id)
            if existing is None or chunk.score > existing.score:
                best_chunk[chunk_id] = chunk

    ordered_ids = sorted(scores, key=lambda cid: scores[cid], reverse=True)
    return [
        best_chunk[chunk_id].model_copy(update={"score": scores[chunk_id]})
        for chunk_id in ordered_ids
    ]


def dedupe_queries(queries: list[str]) -> list[str]:
    """Drop empty duplicates while preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for q in queries:
        text = q.strip()
        if not text or text in seen:
            continue
        seen.add(text)
        out.append(text)
    return out
