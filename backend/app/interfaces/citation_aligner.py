"""Citation alignment interface (IM08)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import Citation


@runtime_checkable
class ICitationAligner(Protocol):
    """Parse [n] markers in answers and align citation metadata."""

    def extract_cited_indices(self, answer: str, max_index: int) -> list[int]:
        """Return unique valid 1-based indices cited in the answer, in order."""

        ...

    def mark_citations(
        self,
        citations: list[Citation],
        cited_indices: list[int],
    ) -> list[Citation]:
        """Set ``cited`` on each citation; empty ``cited_indices`` keeps all cited (fallback)."""

        ...

    def sse_citations(
        self,
        citations: list[Citation],
        cited_indices: list[int],
    ) -> list[Citation]:
        """Citations for SSE: only cited items when indices present, else all (fallback)."""

        ...
