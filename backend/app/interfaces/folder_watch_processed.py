"""Processed-file ledger for folder watch (IM23)."""

from __future__ import annotations

from typing import Protocol


class IFolderWatchProcessedStore(Protocol):
    """Tracks successfully ingested path snapshots to avoid duplicate work."""

    def should_ingest(self, key: str) -> bool:
        """Return True when this snapshot has not been ingested yet."""
        ...

    def mark_processed(self, key: str) -> None:
        """Record a successful ingest for the given snapshot key."""
        ...
