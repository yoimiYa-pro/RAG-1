"""M11 SQLite repository tests (offline, in-memory / temp DB)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.dependencies import get_container, reset_container
from app.exceptions import NotFoundError
from app.interfaces import IDocumentRepository, ISessionRepository
from app.repositories.database import init_database, to_sync_sqlite_url
from app.repositories.document_repo import SqlDocumentRepository
from app.repositories.models import ChunkRow, DocumentRow
from app.repositories.session_repo import SqlSessionRepository
from app.schemas.types import ChunkRecord, DocumentMeta, MessageRecord


@pytest.fixture
def session_factory(tmp_path: Path) -> sessionmaker[Session]:
    db_path = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    init_database(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def doc_repo(session_factory: sessionmaker[Session]) -> SqlDocumentRepository:
    return SqlDocumentRepository(session_factory)


@pytest.fixture
def sess_repo(session_factory: sessionmaker[Session]) -> SqlSessionRepository:
    return SqlSessionRepository(session_factory)


def _sample_document(doc_id: str = "doc-1", *, file_hash: str | None = None) -> DocumentMeta:
    now = datetime(2026, 6, 4, 12, 0, 0, tzinfo=UTC)
    return DocumentMeta(
        id=doc_id,
        filename="report.pdf",
        file_type="pdf",
        file_path=f"/data/files/{doc_id}.pdf",
        file_hash=file_hash if file_hash is not None else f"hash-{doc_id}",
        status="pending",
        chunk_count=0,
        created_at=now,
        updated_at=now,
    )


def test_to_sync_sqlite_url_converts_aiosqlite() -> None:
    assert to_sync_sqlite_url("sqlite+aiosqlite:///./data/rag.db") == "sqlite:///./data/rag.db"
    assert to_sync_sqlite_url("sqlite:///memory.db") == "sqlite:///memory.db"


def test_create_and_list_documents(doc_repo: SqlDocumentRepository) -> None:
    doc_repo.create_document(_sample_document("doc-a"))
    doc_repo.create_document(_sample_document("doc-b"))
    docs = doc_repo.list_documents()
    assert len(docs) == 2
    ids = {d.id for d in docs}
    assert ids == {"doc-a", "doc-b"}
    assert docs[0].filename == "report.pdf"


def test_add_chunks_and_get_chunk(doc_repo: SqlDocumentRepository) -> None:
    doc_repo.create_document(_sample_document())
    chunks = [
        ChunkRecord(
            id="chunk-0",
            document_id="doc-1",
            chunk_index=0,
            content="第一段",
            position_meta={"page": 1},
        ),
        ChunkRecord(
            id="chunk-1",
            document_id="doc-1",
            chunk_index=1,
            content="第二段",
            position_meta={"page": 2},
        ),
    ]
    doc_repo.add_chunks("doc-1", chunks)
    found = doc_repo.get_chunk("chunk-1")
    assert found is not None
    assert found.content == "第二段"
    assert found.position_meta == {"page": 2}
    listed = doc_repo.list_documents()
    assert listed[0].chunk_count == 2


def test_get_document_by_id(doc_repo: SqlDocumentRepository) -> None:
    doc_repo.create_document(_sample_document("doc-x"))
    found = doc_repo.get_document("doc-x")
    assert found is not None
    assert found.id == "doc-x"
    assert doc_repo.get_document("no-such") is None


def test_get_chunk_returns_none_when_missing(doc_repo: SqlDocumentRepository) -> None:
    assert doc_repo.get_chunk("no-chunk") is None


def test_add_chunks_raises_when_document_missing(doc_repo: SqlDocumentRepository) -> None:
    with pytest.raises(NotFoundError):
        doc_repo.add_chunks(
            "missing",
            [
                ChunkRecord(
                    id="c1",
                    document_id="missing",
                    chunk_index=0,
                    content="x",
                )
            ],
        )


def test_delete_document_cascades_chunks(
    doc_repo: SqlDocumentRepository,
    session_factory: sessionmaker[Session],
) -> None:
    doc_repo.create_document(_sample_document())
    doc_repo.add_chunks(
        "doc-1",
        [
            ChunkRecord(
                id="chunk-x",
                document_id="doc-1",
                chunk_index=0,
                content="text",
            )
        ],
    )
    doc_repo.delete_document("doc-1")
    assert doc_repo.list_documents() == []
    assert doc_repo.get_chunk("chunk-x") is None
    with session_factory() as session:
        assert session.scalar(select(ChunkRow).where(ChunkRow.id == "chunk-x")) is None
        assert session.get(DocumentRow, "doc-1") is None


def test_delete_document_noop_when_missing(doc_repo: SqlDocumentRepository) -> None:
    doc_repo.delete_document("ghost")


def test_create_session_and_list(sess_repo: SqlSessionRepository) -> None:
    sid = sess_repo.create_session("测试会话")
    sessions = sess_repo.list_sessions()
    assert len(sessions) == 1
    assert sessions[0].id == sid
    assert sessions[0].title == "测试会话"


def test_update_session_title(sess_repo: SqlSessionRepository) -> None:
    sid = sess_repo.create_session("新会话")
    sess_repo.update_session_title(sid, "AHP 简介")
    sessions = sess_repo.list_sessions()
    assert sessions[0].title == "AHP 简介"


def test_add_message_and_get_messages_chronological(sess_repo: SqlSessionRepository) -> None:
    sid = sess_repo.create_session(None)
    t1 = datetime(2026, 6, 4, 10, 0, 0, tzinfo=UTC)
    t2 = datetime(2026, 6, 4, 10, 1, 0, tzinfo=UTC)
    citations = [
        {
            "document_id": "doc-1",
            "filename": "a.pdf",
            "position_meta": {"page": 1},
            "snippet": "引用片段",
        }
    ]
    sess_repo.add_message(
        sid,
        MessageRecord(
            id="msg-2",
            session_id=sid,
            role="assistant",
            content="回答",
            citations=citations,
            created_at=t2,
        ),
    )
    sess_repo.add_message(
        sid,
        MessageRecord(
            id="msg-1",
            session_id=sid,
            role="user",
            content="问题",
            created_at=t1,
        ),
    )
    messages = sess_repo.get_messages(sid)
    assert [m.id for m in messages] == ["msg-1", "msg-2"]
    assert messages[1].citations == citations


def test_add_message_raises_when_session_missing(sess_repo: SqlSessionRepository) -> None:
    with pytest.raises(NotFoundError):
        sess_repo.add_message(
            "bad-session",
            MessageRecord(
                id="m1",
                session_id="bad-session",
                role="user",
                content="hi",
            ),
        )


def test_get_messages_empty_for_unknown_session(sess_repo: SqlSessionRepository) -> None:
    assert sess_repo.get_messages("unknown") == []


def test_find_by_hash(doc_repo: SqlDocumentRepository) -> None:
    doc_repo.create_document(_sample_document("doc-hash"))
    found = doc_repo.find_by_hash("hash-doc-hash")
    assert found is not None
    assert found.id == "doc-hash"
    assert doc_repo.find_by_hash("missing") is None


def test_update_document(doc_repo: SqlDocumentRepository) -> None:
    doc_repo.create_document(_sample_document())
    updated = _sample_document().model_copy(
        update={
            "filename": "updated.pdf",
            "status": "indexed",
            "chunk_count": 9,
        },
    )
    doc_repo.update_document(updated)
    listed = doc_repo.list_documents()[0]
    assert listed.filename == "updated.pdf"
    assert listed.status == "indexed"
    assert listed.chunk_count == 9


def test_clear_chunks(doc_repo: SqlDocumentRepository) -> None:
    doc_repo.create_document(_sample_document())
    doc_repo.add_chunks(
        "doc-1",
        [
            ChunkRecord(
                id="chunk-a",
                document_id="doc-1",
                chunk_index=0,
                content="a",
            ),
        ],
    )
    doc_repo.clear_chunks("doc-1")
    assert doc_repo.get_chunk("chunk-a") is None
    assert doc_repo.list_documents()[0].chunk_count == 0


def test_add_chunks_empty_list_is_noop(doc_repo: SqlDocumentRepository) -> None:
    doc_repo.create_document(_sample_document())
    doc_repo.add_chunks("doc-1", [])
    assert doc_repo.list_documents()[0].chunk_count == 0


def test_repositories_satisfy_protocols(
    doc_repo: SqlDocumentRepository,
    sess_repo: SqlSessionRepository,
) -> None:
    assert isinstance(doc_repo, IDocumentRepository)
    assert isinstance(sess_repo, ISessionRepository)


def test_di_wires_repositories(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reset_container()
    db = tmp_path / "di.db"
    files = tmp_path / "files"
    monkeypatch.setenv("SQLITE_URL", f"sqlite+aiosqlite:///{db}")
    monkeypatch.setenv("FILE_STORE_DIR", str(files))
    from app.config import reset_settings

    reset_settings()
    reset_container()
    container = get_container()
    assert container.document_repo is not None
    assert container.session_repo is not None
    doc_id = container.document_repo.create_document(_sample_document("di-doc"))
    assert doc_id == "di-doc"
    sid = container.session_repo.create_session("di")
    assert sid
