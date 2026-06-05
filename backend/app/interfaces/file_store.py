"""File storage interface."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class IFileStore(Protocol):
    """Store uploaded raw files on disk."""

    def save(self, content: bytes, filename: str, document_id: str) -> str:
        """Save file content; returns storage path."""
        ...

    def get_path(self, document_id: str) -> str:
        """Get stored file path for a document."""
        ...

    def delete(self, document_id: str) -> None:
        """Delete stored file for a document."""
        ...
