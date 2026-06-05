"""Reranker interface (extension point; MVP not implemented)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import ScoredChunk


@runtime_checkable
class IReranker(Protocol):
    """Re-rank retrieved chunks by relevance to the query."""

    def rerank(self, query: str, chunks: list[ScoredChunk]) -> list[ScoredChunk]:
        """Return chunks reordered (and optionally rescored) by relevance."""
        ...
