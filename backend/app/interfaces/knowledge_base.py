"""Knowledge base repository interface (IM21)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import KnowledgeBaseMeta


@runtime_checkable
class IKnowledgeBaseRepository(Protocol):
    """CRUD for knowledge base definitions."""

    def list_knowledge_bases(self) -> list[KnowledgeBaseMeta]:
        """List all knowledge bases."""
        ...

    def get_knowledge_base(self, kb_id: str) -> KnowledgeBaseMeta | None:
        """Return a knowledge base by id."""
        ...

    def create_knowledge_base(self, meta: KnowledgeBaseMeta) -> str:
        """Persist a new knowledge base."""
        ...

    def update_knowledge_base(self, meta: KnowledgeBaseMeta) -> None:
        """Update name/description."""
        ...

    def delete_knowledge_base(self, kb_id: str) -> None:
        """Delete when no documents reference it."""
        ...

    def count_documents(self, kb_id: str) -> int:
        """Count documents assigned to a knowledge base."""
        ...
