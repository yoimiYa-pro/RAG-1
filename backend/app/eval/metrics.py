"""Offline evaluation metrics (IM31)."""

from __future__ import annotations


def recall_at_k(retrieved_doc_ids: list[str], expected: set[str], k: int) -> float:
    """Fraction of expected document IDs found within the top-k retrieved results."""
    if not expected:
        return 1.0
    if k <= 0:
        return 0.0
    top_k_ids = set(retrieved_doc_ids[:k])
    hits = len(expected & top_k_ids)
    return hits / len(expected)


def mrr(retrieved_doc_ids: list[str], expected: set[str]) -> float:
    """Reciprocal rank of the first relevant document (0.0 if none found)."""
    if not expected:
        return 1.0
    for rank, doc_id in enumerate(retrieved_doc_ids, start=1):
        if doc_id in expected:
            return 1.0 / rank
    return 0.0


def citation_coverage(cited: list[int], total: int) -> float:
    """Share of retrieved chunks that were cited in the answer (unique indices)."""
    if total <= 0:
        return 0.0
    return len(set(cited)) / total
