"""Embedding service interface."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class IEmbedder(Protocol):
    """Embed documents and queries into a shared vector space."""

    @property
    def dim(self) -> int:
        """Vector dimension."""
        ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple document texts."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text."""
        ...
