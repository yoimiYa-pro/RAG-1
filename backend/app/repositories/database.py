"""Database engine and session factory helpers (M11)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.repositories.models import Base


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection: object, _connection_record: object) -> None:
    """Enable foreign keys so ON DELETE CASCADE works on SQLite."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")


def to_sync_sqlite_url(url: str) -> str:
    """Convert async SQLite URL to sync driver for SQLAlchemy sync API."""
    if url.startswith("sqlite+aiosqlite:"):
        return url.replace("sqlite+aiosqlite:", "sqlite:", 1)
    return url


def _ensure_sqlite_parent_dir(sync_url: str) -> None:
    if not sync_url.startswith("sqlite:///"):
        return
    db_path = sync_url.removeprefix("sqlite:///")
    if db_path in (":memory:", ""):
        return
    Path(db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)


def create_engine_from_url(url: str) -> Engine:
    """Create a sync SQLAlchemy engine from settings URL."""
    sync_url = to_sync_sqlite_url(url)
    _ensure_sqlite_parent_dir(sync_url)
    connect_args: dict[str, object] = {}
    if sync_url.startswith("sqlite:"):
        connect_args["check_same_thread"] = False
    return create_engine(sync_url, connect_args=connect_args)


def _status_rank(status: str) -> int:
    """Prefer keeping indexed rows when deduplicating file_hash (IM04)."""
    order = {"indexed": 0, "indexing": 1, "failed": 2, "pending": 3}
    return order.get(status, 4)


def _migrate_documents_file_hash_unique(engine: Engine) -> None:
    """Deduplicate file_hash values and add a unique index (IM04)."""
    if not str(engine.url).startswith("sqlite"):
        return
    with engine.begin() as conn:
        table_rows = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='documents'")
        ).fetchall()
        if not table_rows:
            return
        index_rows = conn.execute(text("PRAGMA index_list(documents)")).fetchall()
        index_names = {row[1] for row in index_rows}
        if "uq_documents_file_hash" in index_names:
            return

        dup_hashes = conn.execute(
            text("SELECT file_hash FROM documents GROUP BY file_hash HAVING COUNT(*) > 1")
        ).fetchall()
        for (file_hash,) in dup_hashes:
            rows = conn.execute(
                text("SELECT id, status, updated_at FROM documents WHERE file_hash = :file_hash"),
                {"file_hash": file_hash},
            ).fetchall()
            rows_sorted = sorted(
                rows,
                key=lambda row: (_status_rank(str(row[1])), str(row[2])),
            )
            for row in rows_sorted[1:]:
                conn.execute(
                    text("DELETE FROM documents WHERE id = :id"),
                    {"id": row[0]},
                )

        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_file_hash ON documents (file_hash)"
            )
        )


def _migrate_multi_kb(engine: Engine) -> None:
    """Add knowledge_bases table and documents kb_id/tags columns (IM21)."""
    if not str(engine.url).startswith("sqlite"):
        return
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS knowledge_bases (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
        )
        now_expr = "datetime('now')"
        conn.execute(
            text(
                f"""
                INSERT INTO knowledge_bases (id, name, description, created_at, updated_at)
                SELECT 'default', '默认知识库', NULL, {now_expr}, {now_expr}
                WHERE NOT EXISTS (
                    SELECT 1 FROM knowledge_bases WHERE id = 'default'
                )
                """
            )
        )
        table_rows = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='documents'")
        ).fetchall()
        if not table_rows:
            return
        doc_cols = conn.execute(text("PRAGMA table_info(documents)")).fetchall()
        doc_names = {row[1] for row in doc_cols}
        if "kb_id" not in doc_names:
            conn.execute(
                text("ALTER TABLE documents ADD COLUMN kb_id TEXT NOT NULL DEFAULT 'default'")
            )
        if "tags" not in doc_names:
            conn.execute(text("ALTER TABLE documents ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'"))


def _migrate_sessions_columns(engine: Engine) -> None:
    """Add sessions columns for existing SQLite databases."""
    if not str(engine.url).startswith("sqlite"):
        return
    with engine.begin() as conn:
        rows = conn.execute(text("PRAGMA table_info(sessions)")).fetchall()
        names = {row[1] for row in rows}
        if "archived" not in names:
            conn.execute(
                text("ALTER TABLE sessions ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")
            )
        if "title_manual" not in names:
            conn.execute(
                text("ALTER TABLE sessions ADD COLUMN title_manual INTEGER NOT NULL DEFAULT 0")
            )
        if "summary" not in names:
            conn.execute(text("ALTER TABLE sessions ADD COLUMN summary TEXT"))


def init_database(engine: Engine) -> None:
    """Create all tables if they do not exist."""
    Base.metadata.create_all(engine)
    _migrate_documents_file_hash_unique(engine)
    _migrate_multi_kb(engine)
    _migrate_sessions_columns(engine)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Build a session factory bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
