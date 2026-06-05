"""Document parser interface."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import ParsedSegment


@runtime_checkable
class IDocumentParser(Protocol):
    """Parse documents into text segments with position metadata."""

    def supports(self, filename: str) -> bool:
        """Whether this parser supports the given filename."""
        ...

    def parse(self, file_path: str) -> list[ParsedSegment]:
        """Parse a file from disk into segments."""
        ...
