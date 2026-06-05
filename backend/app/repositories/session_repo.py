"""SQLite session repository implementation (M11)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.exceptions import NotFoundError
from app.repositories.models import MessageRow, SessionRow
from app.schemas.types import MessageRecord, SessionMeta


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SqlSessionRepository:
    """SQLAlchemy-backed ISessionRepository."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def create_session(self, title: str | None) -> str:
        session_id = str(uuid.uuid4())
        now = _utc_now()
        row = SessionRow(
            id=session_id,
            title=title,
            archived=False,
            title_manual=False,
            created_at=now,
            updated_at=now,
        )
        with self._session_factory() as session:
            session.add(row)
            session.commit()
        return session_id

    def list_sessions(self, *, archived: bool = False) -> list[SessionMeta]:
        with self._session_factory() as session:
            stmt = select(SessionRow).where(SessionRow.archived == archived)
            rows = session.scalars(stmt.order_by(SessionRow.updated_at.desc())).all()
            return [_session_row_to_meta(row) for row in rows]

    def get_session(self, session_id: str) -> SessionMeta | None:
        with self._session_factory() as session:
            row = session.get(SessionRow, session_id)
            if row is None:
                return None
            return _session_row_to_meta(row)

    def add_message(self, session_id: str, msg: MessageRecord) -> str:
        now = _utc_now()
        created = msg.created_at if msg.created_at is not None else now
        with self._session_factory() as session:
            sess = session.get(SessionRow, session_id)
            if sess is None:
                raise NotFoundError(
                    message="会话不存在",
                    detail=f"session_id={session_id}",
                )
            row = MessageRow(
                id=msg.id,
                session_id=session_id,
                role=msg.role,
                content=msg.content,
                citations=msg.citations,
                created_at=created,
            )
            session.add(row)
            sess.updated_at = now
            session.commit()
        return msg.id

    def get_messages(self, session_id: str) -> list[MessageRecord]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(MessageRow)
                .where(MessageRow.session_id == session_id)
                .order_by(MessageRow.created_at.asc())
            ).all()
            return [_message_row_to_record(row) for row in rows]

    def update_session_title(
        self,
        session_id: str,
        title: str,
        *,
        manual: bool = False,
    ) -> None:
        with self._session_factory() as session:
            sess = session.get(SessionRow, session_id)
            if sess is None:
                raise NotFoundError(
                    message="会话不存在",
                    detail=f"session_id={session_id}",
                )
            sess.title = title
            if manual:
                sess.title_manual = True
            sess.updated_at = _utc_now()
            session.commit()

    def set_session_archived(self, session_id: str, *, archived: bool) -> None:
        with self._session_factory() as session:
            sess = session.get(SessionRow, session_id)
            if sess is None:
                raise NotFoundError(
                    message="会话不存在",
                    detail=f"session_id={session_id}",
                )
            sess.archived = archived
            sess.updated_at = _utc_now()
            session.commit()

    def delete_session(self, session_id: str) -> None:
        with self._session_factory() as session:
            row = session.get(SessionRow, session_id)
            if row is None:
                raise NotFoundError(
                    message="会话不存在",
                    detail=f"session_id={session_id}",
                )
            session.delete(row)
            session.commit()

    def update_session_summary(self, session_id: str, summary: str) -> None:
        with self._session_factory() as session:
            sess = session.get(SessionRow, session_id)
            if sess is None:
                raise NotFoundError(
                    message="会话不存在",
                    detail=f"session_id={session_id}",
                )
            sess.summary = summary
            sess.updated_at = _utc_now()
            session.commit()


def _as_utc(dt: datetime) -> datetime:
    """SQLite may return naive datetimes that were stored as UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _session_row_to_meta(row: SessionRow) -> SessionMeta:
    return SessionMeta(
        id=row.id,
        title=row.title,
        archived=bool(row.archived),
        title_manual=bool(row.title_manual),
        summary=row.summary,
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
    )


def _message_row_to_record(row: MessageRow) -> MessageRecord:
    return MessageRecord(
        id=row.id,
        session_id=row.session_id,
        role=row.role,  # type: ignore[arg-type]
        content=row.content,
        citations=row.citations,
        created_at=_as_utc(row.created_at),
    )
