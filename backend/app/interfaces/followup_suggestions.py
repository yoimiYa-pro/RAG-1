"""Follow-up question suggestion generator interface (IM29)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import ScoredChunk


@runtime_checkable
class IFollowupSuggestionGenerator(Protocol):
    """Generate related follow-up questions after a RAG answer."""

    async def generate(
        self,
        *,
        question: str,
        answer: str,
        chunks: list[ScoredChunk],
    ) -> list[str]:
        """Return up to 3 short follow-up questions; empty on failure."""
        ...
