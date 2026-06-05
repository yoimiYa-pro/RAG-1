"""SQLite document repository implementation (M11)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.exceptions import DuplicateFileHashError, NotFoundError
from app.repositories.models import ChunkRow, DocumentRow
from app.schemas.types import ChunkRecord, DocumentMeta


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SqlDocumentRepository:
    """SQLAlchemy-backed IDocumentRepository."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def create_document(self, meta: DocumentMeta) -> str:
        now = _utc_now()
        created = meta.created_at if meta.created_at is not None else now
        updated = meta.updated_at if meta.updated_at is not None else now
        row = DocumentRow(
            id=meta.id,
            filename=meta.filename,
            file_type=meta.file_type,
            file_path=meta.file_path,
            file_hash=meta.file_hash,
            status=meta.status,
            chunk_count=meta.chunk_count,
            kb_id=meta.kb_id,
            tags=list(meta.tags),
            created_at=created,
            updated_at=updated,
        )
        with self._session_factory() as session:
            session.add(row)
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                if "file_hash" in str(exc).lower() or "uq_documents_file_hash" in str(exc):
                    raise DuplicateFileHashError(file_hash=meta.file_hash) from exc
                raise
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        if not chunks:
            return
        now = _utc_now()
        with self._session_factory() as session:
            doc = session.get(DocumentRow, document_id)
            if doc is None:
                raise NotFoundError(
                    message="文档不存在",
                    detail=f"document_id={document_id}",
                )
            for chunk in chunks:
                session.add(
                    ChunkRow(
                        id=chunk.id,
                        document_id=document_id,
                        chunk_index=chunk.chunk_index,
                        content=chunk.content,
                        position_meta=chunk.position_meta,
                    )
                )
            doc.chunk_count += len(chunks)
            doc.updated_at = now
            session.commit()

    def get_chunk(self, chunk_id: str) -> ChunkRecord | None:
        with self._session_factory() as session:
            row = session.get(ChunkRow, chunk_id)
            if row is None:
                return None
            return _chunk_row_to_record(row)

    def list_chunks_for_document(
        self,
        document_id: str,
        *,
        limit: int | None = None,
    ) -> list[ChunkRecord]:
        with self._session_factory() as session:
            stmt = (
                select(ChunkRow)
                .where(ChunkRow.document_id == document_id)
                .order_by(ChunkRow.chunk_index)
            )
            if limit is not None:
                stmt = stmt.limit(limit)
            rows = session.scalars(stmt).all()
            return [_chunk_row_to_record(row) for row in rows]

    def list_documents(self) -> list[DocumentMeta]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(DocumentRow).order_by(DocumentRow.created_at.desc())
            ).all()
            return [_document_row_to_meta(row) for row in rows]

    def get_document(self, document_id: str) -> DocumentMeta | None:
        with self._session_factory() as session:
            row = session.get(DocumentRow, document_id)
            if row is None:
                return None
            return _document_row_to_meta(row)

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        with self._session_factory() as session:
            row = session.scalars(
                select(DocumentRow).where(DocumentRow.file_hash == file_hash).limit(1)
            ).first()
            if row is None:
                return None
            return _document_row_to_meta(row)

    def update_document(self, meta: DocumentMeta) -> None:
        now = _utc_now()
        with self._session_factory() as session:
            doc = session.get(DocumentRow, meta.id)
            if doc is None:
                raise NotFoundError(
                    message="文档不存在",
                    detail=f"document_id={meta.id}",
                )
            doc.filename = meta.filename
            doc.file_type = meta.file_type
            doc.file_path = meta.file_path
            doc.file_hash = meta.file_hash
            doc.status = meta.status
            doc.chunk_count = meta.chunk_count
            doc.kb_id = meta.kb_id
            doc.tags = list(meta.tags)
            doc.updated_at = meta.updated_at if meta.updated_at is not None else now
            session.commit()

    def clear_chunks(self, document_id: str) -> None:
        now = _utc_now()
        with self._session_factory() as session:
            doc = session.get(DocumentRow, document_id)
            if doc is None:
                raise NotFoundError(
                    message="文档不存在",
                    detail=f"document_id={document_id}",
                )
            session.execute(delete(ChunkRow).where(ChunkRow.document_id == document_id))
            doc.chunk_count = 0
            doc.updated_at = now
            session.commit()

    def delete_document(self, document_id: str) -> None:
        with self._session_factory() as session:
            doc = session.get(DocumentRow, document_id)
            if doc is not None:
                session.delete(doc)
                session.commit()


def _document_row_to_meta(row: DocumentRow) -> DocumentMeta:
    tags = row.tags if isinstance(row.tags, list) else []
    return DocumentMeta(
        id=row.id,
        filename=row.filename,
        file_type=row.file_type,
        file_path=row.file_path,
        file_hash=row.file_hash,
        status=row.status,  # type: ignore[arg-type]
        chunk_count=row.chunk_count,
        kb_id=row.kb_id,
        tags=[str(item) for item in tags],
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _chunk_row_to_record(row: ChunkRow) -> ChunkRecord:
    return ChunkRecord(
        id=row.id,
        document_id=row.document_id,
        chunk_index=row.chunk_index,
        content=row.content,
        position_meta=row.position_meta,
    )
