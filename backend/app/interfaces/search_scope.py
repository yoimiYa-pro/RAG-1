"""Search scope filter builder interface (IM10)."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class ISearchScopeFilterBuilder(Protocol):
    """Build vector-store filter dict from document/tag scope."""

    def build_filter(
        self,
        document_ids: list[str] | None,
        tags: list[str] | None,
        kb_ids: list[str] | None = None,
    ) -> dict[str, Any] | None:
        """Return filter spec or None when scope is unrestricted."""
        ...
