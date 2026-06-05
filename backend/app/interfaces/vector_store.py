"""Vector store interface."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from app.schemas.types import ScoredChunk, VectorPoint


@runtime_checkable
class IVectorStore(Protocol):
    """Vector database operations."""

    def upsert(self, points: list[VectorPoint]) -> None:
        """Insert or update vector points."""
        ...

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        """Search similar chunks by query vector (optional sparse for hybrid)."""
        ...

    def delete_by_document(self, document_id: str) -> None:
        """Delete all points belonging to a document."""
        ...

    def update_payload_by_document(
        self,
        document_id: str,
        payload_patch: dict[str, Any],
    ) -> None:
        """Patch payload fields on all points for a document (IM21)."""
        ...
