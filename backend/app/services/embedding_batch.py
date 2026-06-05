"""Batch embedding helper for ingestion (IM03)."""

from __future__ import annotations

from app.interfaces import IEmbedder


def embed_in_batches(
    embedder: IEmbedder,
    texts: list[str],
    batch_size: int,
) -> list[list[float]]:
    """Embed texts in fixed-size batches, preserving order."""
    if not texts:
        return []
    if batch_size <= 0:
        batch_size = len(texts)
    out: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        out.extend(embedder.embed_documents(texts[start : start + batch_size]))
    return out
