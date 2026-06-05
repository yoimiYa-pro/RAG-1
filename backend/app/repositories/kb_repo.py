"""SQLite knowledge base repository (IM21)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.exceptions import AppError, NotFoundError
from app.repositories.models import DocumentRow, KnowledgeBaseRow
from app.schemas.types import KnowledgeBaseMeta


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SqlKnowledgeBaseRepository:
    """SQLAlchemy-backed IKnowledgeBaseRepository."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def list_knowledge_bases(self) -> list[KnowledgeBaseMeta]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(KnowledgeBaseRow).order_by(KnowledgeBaseRow.created_at.asc())
            ).all()
            return [_kb_row_to_meta(row) for row in rows]

    def get_knowledge_base(self, kb_id: str) -> KnowledgeBaseMeta | None:
        with self._session_factory() as session:
            row = session.get(KnowledgeBaseRow, kb_id)
            if row is None:
                return None
            return _kb_row_to_meta(row)

    def create_knowledge_base(self, meta: KnowledgeBaseMeta) -> str:
        now = _utc_now()
        created = meta.created_at if meta.created_at is not None else now
        updated = meta.updated_at if meta.updated_at is not None else now
        row = KnowledgeBaseRow(
            id=meta.id,
            name=meta.name,
            description=meta.description,
            created_at=created,
            updated_at=updated,
        )
        with self._session_factory() as session:
            session.add(row)
            session.commit()
        return meta.id

    def update_knowledge_base(self, meta: KnowledgeBaseMeta) -> None:
        now = _utc_now()
        with self._session_factory() as session:
            row = session.get(KnowledgeBaseRow, meta.id)
            if row is None:
                raise NotFoundError(
                    message="知识库不存在",
                    detail=f"kb_id={meta.id}",
                )
            row.name = meta.name
            row.description = meta.description
            row.updated_at = meta.updated_at if meta.updated_at is not None else now
            session.commit()

    def delete_knowledge_base(self, kb_id: str) -> None:
        if kb_id == "default":
            raise AppError(
                "kb_delete_forbidden",
                "默认知识库不可删除",
                status_code=409,
            )
        with self._session_factory() as session:
            doc_count = session.scalar(
                select(func.count()).select_from(DocumentRow).where(DocumentRow.kb_id == kb_id)
            )
            if int(doc_count or 0) > 0:
                raise AppError(
                    "kb_not_empty",
                    "知识库内仍有文档，无法删除",
                    status_code=409,
                )
            row = session.get(KnowledgeBaseRow, kb_id)
            if row is None:
                raise NotFoundError(
                    message="知识库不存在",
                    detail=f"kb_id={kb_id}",
                )
            session.delete(row)
            session.commit()

    def count_documents(self, kb_id: str) -> int:
        with self._session_factory() as session:
            count = session.scalar(
                select(func.count()).select_from(DocumentRow).where(DocumentRow.kb_id == kb_id)
            )
            return int(count or 0)


def _kb_row_to_meta(row: KnowledgeBaseRow) -> KnowledgeBaseMeta:
    return KnowledgeBaseMeta(
        id=row.id,
        name=row.name,
        description=row.description,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
