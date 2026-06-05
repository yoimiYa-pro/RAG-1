"""R4 knowledge base management tests (reindex + delete linkage)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.api.deps import get_ingestion
from app.exceptions import NotFoundError
from app.main import app
from app.orchestrators.ingestion import IngestionOrchestrator, create_ingestion_orchestrator
from app.schemas.types import (
    ChunkRecord,
    DocumentMeta,
    IngestFile,
    ParsedSegment,
    VectorPoint,
)


class _MemoryDocumentRepository:
    def __init__(self) -> None:
        self._documents: dict[str, DocumentMeta] = {}
        self._chunks: dict[str, list[ChunkRecord]] = {}
        self.deleted_ids: list[str] = []

    def create_document(self, meta: DocumentMeta) -> str:
        self._documents[meta.id] = meta
        self._chunks.setdefault(meta.id, [])
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        self._chunks.setdefault(document_id, []).extend(chunks)
        doc = self._documents[document_id]
        self._documents[document_id] = doc.model_copy(
            update={"chunk_count": doc.chunk_count + len(chunks)},
        )

    def get_chunk(self, chunk_id: str) -> ChunkRecord | None:
        for chunks in self._chunks.values():
            for chunk in chunks:
                if chunk.id == chunk_id:
                    return chunk
        return None

    def list_documents(self) -> list[DocumentMeta]:
        return list(self._documents.values())

    def get_document(self, document_id: str) -> DocumentMeta | None:
        return self._documents.get(document_id)

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        for doc in self._documents.values():
            if doc.file_hash == file_hash:
                return doc
        return None

    def update_document(self, meta: DocumentMeta) -> None:
        self._documents[meta.id] = meta

    def clear_chunks(self, document_id: str) -> None:
        self._chunks[document_id] = []
        doc = self._documents[document_id]
        self._documents[document_id] = doc.model_copy(update={"chunk_count": 0})

    def delete_document(self, document_id: str) -> None:
        self.deleted_ids.append(document_id)
        self._documents.pop(document_id, None)
        self._chunks.pop(document_id, None)


class _FakeVectorStore:
    def __init__(self) -> None:
        self.deleted_docs: list[str] = []
        self.points: list[VectorPoint] = []

    def upsert(self, points: list[VectorPoint]) -> None:
        self.points.extend(points)

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        *,
        filter: dict | None = None,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[object]:
        return []

    def delete_by_document(self, document_id: str) -> None:
        self.deleted_docs.append(document_id)
        self.points = [p for p in self.points if p.payload.get("document_id") != document_id]


class _FakeFileStore:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.deleted: list[str] = []

    def save(self, content: bytes, filename: str, document_id: str) -> str:
        path = self.base / f"{document_id}.md"
        path.write_bytes(content)
        return str(path)

    def get_path(self, document_id: str) -> str:
        return str(self.base / f"{document_id}.md")

    def delete(self, document_id: str) -> None:
        self.deleted.append(document_id)
        path = self.base / f"{document_id}.md"
        if path.exists():
            path.unlink()


class _FakeParser:
    def supports(self, filename: str) -> bool:
        return True

    def parse(self, file_path: str) -> list[ParsedSegment]:
        return [ParsedSegment(text="重索引内容", position_meta={})]


class _FakeEmbedder:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] * 1024 for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0] * 1024


@pytest.fixture
def ingestion_orchestrator(tmp_path: Path) -> IngestionOrchestrator:
    return create_ingestion_orchestrator(
        document_parser=_FakeParser(),  # type: ignore[arg-type]
        embedder=_FakeEmbedder(),  # type: ignore[arg-type]
        vector_store=_FakeVectorStore(),  # type: ignore[arg-type]
        document_repo=_MemoryDocumentRepository(),  # type: ignore[arg-type]
        file_store=_FakeFileStore(tmp_path),  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
async def test_reindex_clears_and_rebuilds(ingestion_orchestrator: IngestionOrchestrator) -> None:
    repo = ingestion_orchestrator._document_repo  # type: ignore[attr-defined]
    file_store = ingestion_orchestrator._file_store  # type: ignore[attr-defined]
    vector = ingestion_orchestrator._vector_store  # type: ignore[attr-defined]

    doc_id = str(uuid.uuid4())
    now = datetime.now(UTC)
    content = b"# hello"
    path = file_store.save(content, "note.md", doc_id)  # type: ignore[union-attr]
    meta = DocumentMeta(
        id=doc_id,
        filename="note.md",
        file_type="md",
        file_path=path,
        file_hash="old",
        status="indexed",
        chunk_count=1,
        created_at=now,
        updated_at=now,
    )
    repo.create_document(meta)  # type: ignore[union-attr]
    repo.add_chunks(  # type: ignore[union-attr]
        doc_id,
        [
            ChunkRecord(
                id="old-chunk",
                document_id=doc_id,
                chunk_index=0,
                content="old",
            ),
        ],
    )
    vector.upsert(  # type: ignore[union-attr]
        [
            VectorPoint(
                id="old-chunk",
                vector=[1.0] * 1024,
                payload={"document_id": doc_id, "content": "old"},
            ),
        ],
    )

    result = await ingestion_orchestrator.reindex_document(doc_id)
    assert result.status == "indexed"
    assert result.chunk_count >= 1
    assert doc_id in vector.deleted_docs  # type: ignore[union-attr]
    chunks = repo._chunks.get(doc_id, [])  # type: ignore[union-attr]
    assert all(c.content != "old" for c in chunks)


@pytest.mark.asyncio
async def test_delete_document_linkage(ingestion_orchestrator: IngestionOrchestrator) -> None:
    repo = ingestion_orchestrator._document_repo  # type: ignore[attr-defined]
    vector = ingestion_orchestrator._vector_store  # type: ignore[attr-defined]
    file_store = ingestion_orchestrator._file_store  # type: ignore[attr-defined]

    result = await ingestion_orchestrator.ingest(
        IngestFile(content=b"text", filename="a.md"),
    )
    doc_id = result.document_id
    ingestion_orchestrator.delete_document(doc_id)
    assert doc_id in repo.deleted_ids  # type: ignore[union-attr]
    assert doc_id in vector.deleted_docs  # type: ignore[union-attr]
    assert doc_id in file_store.deleted  # type: ignore[union-attr]


@pytest.mark.asyncio
async def test_reindex_missing_document(ingestion_orchestrator: IngestionOrchestrator) -> None:
    with pytest.raises(NotFoundError):
        await ingestion_orchestrator.reindex_document("missing")


@pytest.mark.asyncio
async def test_post_reindex_api(
    client: AsyncClient,
    ingestion_orchestrator: IngestionOrchestrator,
) -> None:
    ingest_result = await ingestion_orchestrator.ingest(
        IngestFile(content=b"# doc", filename="x.md"),
    )
    app.dependency_overrides[get_ingestion] = lambda: ingestion_orchestrator
    try:
        resp = await client.post(f"/api/documents/{ingest_result.document_id}/reindex")
        assert resp.status_code == 200
        assert resp.json()["status"] == "indexed"
    finally:
        app.dependency_overrides.pop(get_ingestion, None)
