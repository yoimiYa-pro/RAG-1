"""Near-duplicate document detection interface (IM24)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import IngestWarning


@runtime_checkable
class INearDuplicateDetector(Protocol):
    """Detect semantically similar documents after ingest (advisory only)."""

    def check(
        self,
        *,
        document_id: str,
        vectors: list[list[float]],
    ) -> list[IngestWarning]:
        """Return warnings when a similar indexed document is found."""
        ...
