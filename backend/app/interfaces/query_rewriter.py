"""Query rewrite interface for multi-query / HyDE retrieval (IM09)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class IQueryRewriter(Protocol):
    """Expand a user question into multiple retrieval queries."""

    async def expand_queries(self, query: str) -> list[str]:
        """Return retrieval queries; first item is always the original question."""
        ...
