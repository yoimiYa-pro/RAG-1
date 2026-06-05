"""IM05: get_document by primary key — eliminate O(n) list_documents scans."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.exceptions import NotFoundError
from app.orchestrators.ingestion import IngestionOrchestrator
from app.orchestrators.rag_qa import resolve_filename
from app.repositories.database import init_database
from app.repositories.document_repo import SqlDocumentRepository
from app.schemas.types import DocumentMeta, ScoredChunk
from tests.test_m3_ingestion import (
    _FakeEmbedder,
    _FakeFileStore,
    _FakeParser,
    _MemoryDocumentRepository,
)


def _sample_document(doc_id: str = "doc-1") -> DocumentMeta:
    now = datetime(2026, 6, 4, 12, 0, 0, tzinfo=UTC)
    return DocumentMeta(
        id=doc_id,
        filename="report.pdf",
        file_type="pdf",
        file_path="/data/files/doc-1.pdf",
        file_hash="abc123",
        status="pending",
        chunk_count=0,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def sql_doc_repo(tmp_path: Path) -> SqlDocumentRepository:
    db_path = tmp_path / "im05.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    init_database(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return SqlDocumentRepository(factory)


def test_sql_get_document_found(sql_doc_repo: SqlDocumentRepository) -> None:
    sql_doc_repo.create_document(_sample_document("doc-a"))
    found = sql_doc_repo.get_document("doc-a")
    assert found is not None
    assert found.id == "doc-a"
    assert found.filename == "report.pdf"


def test_sql_get_document_missing(sql_doc_repo: SqlDocumentRepository) -> None:
    assert sql_doc_repo.get_document("missing") is None


class _ListSpyDocumentRepository(_MemoryDocumentRepository):
    """Tracks list_documents calls to ensure hot paths avoid full scans."""

    def __init__(self) -> None:
        super().__init__()
        self.list_documents_calls = 0

    def list_documents(self) -> list[DocumentMeta]:
        self.list_documents_calls += 1
        return super().list_documents()


@pytest.fixture
def spy_repo() -> _ListSpyDocumentRepository:
    repo = _ListSpyDocumentRepository()
    repo.create_document(
        DocumentMeta(
            id="doc-1",
            filename="手册.pdf",
            file_type="pdf",
            file_path="/fake/手册.pdf",
            file_hash="abc",
            status="indexed",
            chunk_count=0,
        )
    )
    return repo


def test_resolve_filename_uses_get_document_not_list(spy_repo: _ListSpyDocumentRepository) -> None:
    chunk = ScoredChunk(
        chunk_id="c1",
        document_id="doc-1",
        content="x",
        score=0.5,
        filename=None,
    )
    assert resolve_filename(chunk, spy_repo) == "手册.pdf"
    assert spy_repo.list_documents_calls == 0


@pytest.fixture
def ingestion_with_spy(
    spy_repo: _ListSpyDocumentRepository,
) -> IngestionOrchestrator:
    return IngestionOrchestrator(
        document_parser=_FakeParser(),  # type: ignore[arg-type]
        embedder=_FakeEmbedder(),  # type: ignore[arg-type]
        vector_store=_FakeVectorStoreForSpy(),  # type: ignore[arg-type]
        document_repo=spy_repo,
        file_store=_FakeFileStore(),
    )


class _FakeVectorStoreForSpy:
    def upsert(self, points: list[object]) -> None:
        pass

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[object]:
        return []

    def delete_by_document(self, document_id: str) -> None:
        pass


async def test_delete_document_uses_get_document_not_list(
    ingestion_with_spy: IngestionOrchestrator,
    spy_repo: _ListSpyDocumentRepository,
) -> None:
    spy_repo.list_documents_calls = 0
    ingestion_with_spy.delete_document("doc-1")
    assert spy_repo.list_documents_calls == 0


async def test_reindex_document_uses_get_document_not_list(
    ingestion_with_spy: IngestionOrchestrator,
    spy_repo: _ListSpyDocumentRepository,
    tmp_path: Path,
) -> None:
    txt_file = tmp_path / "doc.txt"
    txt_file.write_bytes(b"reindex body " * 20)
    spy_repo._documents["doc-1"] = spy_repo._documents["doc-1"].model_copy(
        update={
            "filename": "doc.txt",
            "file_path": str(txt_file),
            "file_type": "txt",
            "status": "indexed",
        },
    )
    spy_repo.list_documents_calls = 0
    await ingestion_with_spy.reindex_document("doc-1")
    assert spy_repo.list_documents_calls == 0


def test_mark_failed_uses_get_document_not_list(
    ingestion_with_spy: IngestionOrchestrator,
    spy_repo: _ListSpyDocumentRepository,
) -> None:
    spy_repo.list_documents_calls = 0
    ingestion_with_spy._mark_failed("doc-1")
    assert spy_repo.list_documents_calls == 0
    assert spy_repo.get_document("doc-1") is not None
    assert spy_repo.get_document("doc-1").status == "failed"


async def test_delete_document_not_found_does_not_list(
    ingestion_with_spy: IngestionOrchestrator,
    spy_repo: _ListSpyDocumentRepository,
) -> None:
    spy_repo.list_documents_calls = 0
    with pytest.raises(NotFoundError):
        ingestion_with_spy.delete_document("ghost")
    assert spy_repo.list_documents_calls == 0
