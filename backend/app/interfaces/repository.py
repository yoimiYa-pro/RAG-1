"""Repository interfaces for documents and sessions."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import ChunkRecord, DocumentMeta, MessageRecord, SessionMeta


@runtime_checkable
class IDocumentRepository(Protocol):
    """Document and chunk persistence."""

    def create_document(self, meta: DocumentMeta) -> str:
        """Create a document record; returns document id."""
        ...

    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        """Add chunks for a document."""
        ...

    def get_chunk(self, chunk_id: str) -> ChunkRecord | None:
        """Get a chunk by id."""
        ...

    def list_chunks_for_document(
        self,
        document_id: str,
        *,
        limit: int | None = None,
    ) -> list[ChunkRecord]:
        """List chunks for a document in chunk_index order (IM33)."""
        ...

    def list_documents(self) -> list[DocumentMeta]:
        """List all documents."""
        ...

    def get_document(self, document_id: str) -> DocumentMeta | None:
        """Get a document by primary key."""
        ...

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        """Find a document by content hash, if any."""
        ...

    def update_document(self, meta: DocumentMeta) -> None:
        """Update document metadata fields."""
        ...

    def clear_chunks(self, document_id: str) -> None:
        """Remove all chunks for a document and reset chunk_count."""
        ...

    def delete_document(self, document_id: str) -> None:
        """Delete a document and its chunks."""
        ...


@runtime_checkable
class ISessionRepository(Protocol):
    """Session and message persistence."""

    def create_session(self, title: str | None) -> str:
        """Create a session; returns session id."""
        ...

    def list_sessions(self, *, archived: bool = False) -> list[SessionMeta]:
        """List sessions; default excludes archived."""
        ...

    def get_session(self, session_id: str) -> SessionMeta | None:
        """Get session by id regardless of archive state."""
        ...

    def add_message(self, session_id: str, msg: MessageRecord) -> str:
        """Add a message; returns message id."""
        ...

    def get_messages(self, session_id: str) -> list[MessageRecord]:
        """Get messages for a session in chronological order."""
        ...

    def update_session_title(
        self,
        session_id: str,
        title: str,
        *,
        manual: bool = False,
    ) -> None:
        """Update session display title; manual=True locks auto-renaming."""
        ...

    def set_session_archived(self, session_id: str, *, archived: bool) -> None:
        """Archive or restore a session."""
        ...

    def delete_session(self, session_id: str) -> None:
        """Delete a session and its messages."""
        ...

    def update_session_summary(self, session_id: str, summary: str) -> None:
        """Persist compressed context summary for a session (IM14)."""
        ...
