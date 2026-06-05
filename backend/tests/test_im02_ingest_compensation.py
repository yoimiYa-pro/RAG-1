"""IM02: ingest failure compensation — rollback vectors when add_chunks fails."""

from __future__ import annotations

import pytest

from app.exceptions import ExternalServiceError
from app.orchestrators.ingestion import IngestionOrchestrator
from app.schemas.types import ChunkRecord, IngestFile, VectorPoint
from tests.test_m3_ingestion import (
    _FakeEmbedder,
    _FakeFileStore,
    _FakeParser,
    _MemoryDocumentRepository,
)


class _TrackingVectorStore:
    """Fake vector store that retains points per document until delete."""

    def __init__(self) -> None:
        self.upserted: list[VectorPoint] = []
        self.deleted_documents: list[str] = []
        self._points_by_doc: dict[str, list[VectorPoint]] = {}

    def upsert(self, points: list[VectorPoint]) -> None:
        self.upserted.extend(points)
        for point in points:
            doc_id = point.payload.get("document_id")
            if isinstance(doc_id, str):
                self._points_by_doc.setdefault(doc_id, []).append(point)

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
        self.deleted_documents.append(document_id)
        self._points_by_doc.pop(document_id, None)
        self.upserted = [p for p in self.upserted if p.payload.get("document_id") != document_id]

    def points_for_document(self, document_id: str) -> list[VectorPoint]:
        return list(self._points_by_doc.get(document_id, []))


class _AddChunksFailingRepo(_MemoryDocumentRepository):
    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        raise RuntimeError("simulated add_chunks failure")


@pytest.fixture
def tracking_vector_store() -> _TrackingVectorStore:
    return _TrackingVectorStore()


@pytest.fixture
def failing_repo() -> _AddChunksFailingRepo:
    return _AddChunksFailingRepo()


@pytest.fixture
def compensation_orchestrator(
    failing_repo: _AddChunksFailingRepo,
    tracking_vector_store: _TrackingVectorStore,
) -> IngestionOrchestrator:
    return IngestionOrchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=tracking_vector_store,
        document_repo=failing_repo,
        file_store=_FakeFileStore(),
        chunk_size=64,
        chunk_overlap=8,
    )


@pytest.mark.asyncio
async def test_add_chunks_failure_compensates_vectors_and_marks_failed(
    compensation_orchestrator: IngestionOrchestrator,
    failing_repo: _AddChunksFailingRepo,
    tracking_vector_store: _TrackingVectorStore,
) -> None:
    with pytest.raises(ExternalServiceError):
        await compensation_orchestrator.ingest(
            IngestFile(content=b"compensation case", filename="fail.txt"),
        )

    docs = failing_repo.list_documents()
    assert len(docs) == 1
    doc = docs[0]
    assert doc.status == "failed"
    assert doc.chunk_count == 0
    assert failing_repo._chunks.get(doc.id, []) == []

    assert doc.id in tracking_vector_store.deleted_documents
    assert tracking_vector_store.points_for_document(doc.id) == []
    assert not any(p.payload.get("document_id") == doc.id for p in tracking_vector_store.upserted)


@pytest.mark.asyncio
async def test_add_chunks_failure_delete_by_document_invoked(
    compensation_orchestrator: IngestionOrchestrator,
    tracking_vector_store: _TrackingVectorStore,
) -> None:
    with pytest.raises(ExternalServiceError):
        await compensation_orchestrator.ingest(
            IngestFile(content=b"delete trace", filename="trace.txt"),
        )

    assert len(tracking_vector_store.deleted_documents) >= 1
    assert tracking_vector_store.deleted_documents[0] == tracking_vector_store.deleted_documents[-1]


@pytest.mark.asyncio
async def test_ingest_success_path_unchanged(
    tracking_vector_store: _TrackingVectorStore,
) -> None:
    repo = _MemoryDocumentRepository()
    orchestrator = IngestionOrchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=tracking_vector_store,
        document_repo=repo,
        file_store=_FakeFileStore(),
        chunk_size=64,
        chunk_overlap=8,
    )

    result = await orchestrator.ingest(
        IngestFile(content=b"happy path", filename="ok.txt"),
    )

    assert result.status == "indexed"
    assert result.chunk_count > 0
    assert tracking_vector_store.deleted_documents == []
    assert len(tracking_vector_store.points_for_document(result.document_id)) == (
        result.chunk_count
    )
