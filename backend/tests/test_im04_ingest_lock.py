"""IM04: concurrent ingest deduplication — file_hash lock + unique constraint."""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.exceptions import DuplicateFileHashError
from app.orchestrators.ingestion import IngestionOrchestrator, compute_file_hash
from app.repositories.database import init_database
from app.repositories.document_repo import SqlDocumentRepository
from app.schemas.types import DocumentMeta, IngestFile, ParsedSegment
from tests.test_m3_ingestion import (
    _FakeEmbedder,
    _FakeFileStore,
    _FakeParser,
    _FakeVectorStore,
    _MemoryDocumentRepository,
)


class _SlowParser(_FakeParser):
    """Adds latency so concurrent ingest calls overlap without the lock."""

    def parse(self, file_path: str) -> list[ParsedSegment]:
        time.sleep(0.05)
        return super().parse(file_path)


class _HashUniqueMemoryRepo(_MemoryDocumentRepository):
    """Enforces file_hash uniqueness like SQLite (IM04)."""

    def create_document(self, meta: DocumentMeta) -> str:
        if self.find_by_hash(meta.file_hash) is not None:
            raise DuplicateFileHashError(file_hash=meta.file_hash)
        return super().create_document(meta)


@pytest.fixture
def hash_unique_repo() -> _HashUniqueMemoryRepo:
    return _HashUniqueMemoryRepo()


@pytest.fixture
def concurrent_orchestrator(
    hash_unique_repo: _HashUniqueMemoryRepo,
) -> IngestionOrchestrator:
    return IngestionOrchestrator(
        document_parser=_SlowParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=hash_unique_repo,
        file_store=_FakeFileStore(),
        chunk_size=64,
        chunk_overlap=8,
    )


@pytest.mark.asyncio
async def test_concurrent_ingest_same_file_single_document(
    concurrent_orchestrator: IngestionOrchestrator,
    hash_unique_repo: _HashUniqueMemoryRepo,
) -> None:
    content = b"im04-concurrent-same-hash-payload"
    file_hash = compute_file_hash(content)
    ingest_file = IngestFile(content=content, filename="dup-a.txt")

    results = await asyncio.gather(
        concurrent_orchestrator.ingest(ingest_file),
        concurrent_orchestrator.ingest(
            IngestFile(content=content, filename="dup-b.txt"),
        ),
    )

    by_hash = [d for d in hash_unique_repo.list_documents() if d.file_hash == file_hash]
    assert len(by_hash) == 1
    assert {r.document_id for r in results} == {by_hash[0].id}
    assert all(r.status == "indexed" for r in results)
    assert sum(1 for r in results if r.skipped) == 1
    assert sum(1 for r in results if not r.skipped) == 1


def test_sqlite_file_hash_unique_index(session_factory: sessionmaker[Session]) -> None:
    repo = SqlDocumentRepository(session_factory)
    now = datetime.now(UTC)
    repo.create_document(
        DocumentMeta(
            id="doc-a",
            filename="a.txt",
            file_type="txt",
            file_path="/a",
            file_hash="same-hash",
            status="indexed",
            chunk_count=1,
            created_at=now,
            updated_at=now,
        ),
    )
    with pytest.raises(DuplicateFileHashError):
        repo.create_document(
            DocumentMeta(
                id="doc-b",
                filename="b.txt",
                file_type="txt",
                file_path="/b",
                file_hash="same-hash",
                status="pending",
                chunk_count=0,
                created_at=now,
                updated_at=now,
            ),
        )


@pytest.fixture
def session_factory(tmp_path: Path) -> sessionmaker[Session]:
    db_path = tmp_path / "im04.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    init_database(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def test_migrate_deduplicates_file_hash_before_unique_index(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE documents ("
                "id TEXT PRIMARY KEY, filename TEXT NOT NULL, file_type TEXT NOT NULL, "
                "file_path TEXT NOT NULL, file_hash TEXT NOT NULL, status TEXT NOT NULL, "
                "chunk_count INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO documents VALUES "
                "('old-failed', 'f.txt', 'txt', '/f', 'dup-hash', 'failed', 0, "
                "'2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00'), "
                "('keep-indexed', 'g.txt', 'txt', '/g', 'dup-hash', 'indexed', 3, "
                "'2026-06-01T00:00:00+00:00', '2026-06-01T00:00:00+00:00')"
            )
        )

    init_database(engine)

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id FROM documents WHERE file_hash = 'dup-hash'")
        ).fetchall()
        assert rows == [("keep-indexed",)]
        indexes = conn.execute(text("PRAGMA index_list(documents)")).fetchall()
        assert any(row[1] == "uq_documents_file_hash" for row in indexes)


class _StaleReadRepo(_HashUniqueMemoryRepo):
    """Simulates cross-process race: first find misses, create hits unique constraint."""

    def __init__(self, *, indexing_doc: DocumentMeta) -> None:
        super().__init__()
        self._indexing_doc = indexing_doc
        self._find_calls = 0

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        self._find_calls += 1
        if self._find_calls == 1:
            return None
        if file_hash == self._indexing_doc.file_hash:
            return self._indexing_doc
        return super().find_by_hash(file_hash)

    def create_document(self, meta: DocumentMeta) -> str:
        raise DuplicateFileHashError(file_hash=meta.file_hash)


@pytest.mark.asyncio
async def test_ingest_idempotent_when_create_hits_unique_constraint() -> None:
    content = b"cross-process-indexing"
    file_hash = compute_file_hash(content)
    doc_id = str(uuid.uuid4())
    now = datetime.now(UTC)
    indexing_doc = DocumentMeta(
        id=doc_id,
        filename="peer.txt",
        file_type="txt",
        file_path="",
        file_hash=file_hash,
        status="indexing",
        chunk_count=0,
        created_at=now,
        updated_at=now,
    )
    repo = _StaleReadRepo(indexing_doc=indexing_doc)
    orchestrator = IngestionOrchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=repo,
        file_store=_FakeFileStore(),
        chunk_size=64,
        chunk_overlap=8,
    )
    result = await orchestrator.ingest(
        IngestFile(content=content, filename="local.txt"),
    )
    assert result.document_id == doc_id
    assert result.status == "indexing"
    assert result.skipped is True
