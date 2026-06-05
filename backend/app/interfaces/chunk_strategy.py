"""Text chunking strategy interface (IM11)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import ParsedSegment


@runtime_checkable
class IChunkStrategy(Protocol):
    """Split parsed segments into retrieval-sized chunks."""

    def chunk(
        self,
        segments: list[ParsedSegment],
        *,
        chunk_size: int,
        chunk_overlap: int,
        source_filename: str | None = None,
    ) -> list[ParsedSegment]:
        """Return chunks preserving position metadata where possible."""
        ...
