"""Citation alignment from answer [n] markers (IM08)."""

from __future__ import annotations

import re

from app.schemas.types import Citation

_CITE_RE = re.compile(r"\[(\d+)\]")


def extract_cited_indices(answer: str, max_index: int) -> list[int]:
    """Parse [n] markers in answer, keep valid & unique in order."""

    seen: set[int] = set()

    out: list[int] = []

    for match in _CITE_RE.finditer(answer):
        index = int(match.group(1))

        if 1 <= index <= max_index and index not in seen:
            seen.add(index)

            out.append(index)

    return out


class RegexCitationAligner:
    """Default ICitationAligner using regex extraction of [n] markers."""

    def extract_cited_indices(self, answer: str, max_index: int) -> list[int]:

        return extract_cited_indices(answer, max_index)

    def mark_citations(
        self,
        citations: list[Citation],
        cited_indices: list[int],
    ) -> list[Citation]:

        if not cited_indices:
            return [c.model_copy(update={"cited": True}) for c in citations]

        cited_set = set(cited_indices)

        return [c.model_copy(update={"cited": c.index in cited_set}) for c in citations]

    def sse_citations(
        self,
        citations: list[Citation],
        cited_indices: list[int],
    ) -> list[Citation]:

        if not cited_indices:
            return list(citations)

        return [c for c in citations if c.cited]


def create_citation_aligner() -> RegexCitationAligner:
    """Build the default citation aligner implementation."""

    return RegexCitationAligner()
