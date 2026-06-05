"""M3 ingestion orchestrator tests (offline fakes)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from app.config import reset_settings
from app.dependencies import create_dependencies, reset_container
from app.exceptions import NotFoundError, ValidationAppError
from app.orchestrators.ingestion import (
    IngestionOrchestrator,
    compute_file_hash,
    create_ingestion_orchestrator,
)
from app.schemas.types import (
    ChunkRecord,
    DocumentMeta,
    IngestFile,
    ParsedSegment,
    VectorPoint,
)
from app.services.parser_langchain import chunk_segments


class _MemoryDocumentRepository:
    """In-memory IDocumentRepository for offline ingestion tests."""

    def __init__(self) -> None:
        self._documents: dict[str, DocumentMeta] = {}
        self._chunks: dict[str, list[ChunkRecord]] = {}

    def create_document(self, meta: DocumentMeta) -> str:
        self._documents[meta.id] = meta
        self._chunks.setdefault(meta.id, [])
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        if document_id not in self._documents:
            raise KeyError(document_id)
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

    def list_chunks_for_document(
        self,
        document_id: str,
        *,
        limit: int | None = None,
    ) -> list[ChunkRecord]:
        chunks = list(self._chunks.get(document_id, []))
        chunks.sort(key=lambda c: c.chunk_index)
        if limit is not None:
            return chunks[:limit]
        return chunks

    def list_documents(self) -> list[DocumentMeta]:
        return sorted(
            self._documents.values(),
            key=lambda d: d.created_at or datetime.min.replace(tzinfo=UTC),
            reverse=True,
        )

    def get_document(self, document_id: str) -> DocumentMeta | None:
        return self._documents.get(document_id)

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        for doc in self._documents.values():
            if doc.file_hash == file_hash:
                return doc
        return None

    def update_document(self, meta: DocumentMeta) -> None:
        if meta.id not in self._documents:
            raise KeyError(meta.id)
        self._documents[meta.id] = meta

    def clear_chunks(self, document_id: str) -> None:
        self._chunks[document_id] = []
        doc = self._documents[document_id]
        self._documents[document_id] = doc.model_copy(update={"chunk_count": 0})

    def delete_document(self, document_id: str) -> None:
        self._documents.pop(document_id, None)
        self._chunks.pop(document_id, None)


class _FakeFileStore:
    def __init__(self) -> None:
        self.saved: list[tuple[bytes, str, str]] = []
        self.deleted: list[str] = []
        self._paths: dict[str, str] = {}

    def save(self, content: bytes, filename: str, document_id: str) -> str:
        self.saved.append((content, filename, document_id))
        path = f"/fake/{document_id}/{filename}"
        self._paths[document_id] = path
        return path

    def get_path(self, document_id: str) -> str:
        return self._paths[document_id]

    def delete(self, document_id: str) -> None:
        self.deleted.append(document_id)
        self._paths.pop(document_id, None)


class _FakeParser:
    def __init__(self, segments: list[ParsedSegment] | None = None) -> None:
        self.parsed_paths: list[str] = []
        if segments is not None:
            self._segments = segments
        else:
            self._segments = [
                ParsedSegment(text="第一段内容。" * 30, position_meta={"page": 1}),
                ParsedSegment(text="第二段内容。" * 30, position_meta={"page": 2}),
            ]

    def supports(self, filename: str) -> bool:
        return filename.endswith(".txt")

    def parse(self, file_path: str) -> list[ParsedSegment]:
        self.parsed_paths.append(file_path)
        return list(self._segments)


class _FakeEmbedder:
    def __init__(self) -> None:
        self.last_texts: list[str] | None = None

    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.last_texts = list(texts)
        return [[float(i), 0.0, 0.0, 0.0] for i, _ in enumerate(texts)]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


class _FakeVectorStore:
    def __init__(self) -> None:
        self.upserted: list[VectorPoint] = []
        self.deleted_documents: list[str] = []

    def upsert(self, points: list[VectorPoint]) -> None:
        self.upserted.extend(points)

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[Any]:
        return []

    def delete_by_document(self, document_id: str) -> None:
        self.deleted_documents.append(document_id)


@pytest.fixture
def repo() -> _MemoryDocumentRepository:
    return _MemoryDocumentRepository()


@pytest.fixture
def file_store() -> _FakeFileStore:
    return _FakeFileStore()


@pytest.fixture
def parser() -> _FakeParser:
    return _FakeParser()


@pytest.fixture
def embedder() -> _FakeEmbedder:
    return _FakeEmbedder()


@pytest.fixture
def vector_store() -> _FakeVectorStore:
    return _FakeVectorStore()


@pytest.fixture
def orchestrator(
    parser: _FakeParser,
    embedder: _FakeEmbedder,
    vector_store: _FakeVectorStore,
    repo: _MemoryDocumentRepository,
    file_store: _FakeFileStore,
) -> IngestionOrchestrator:
    return IngestionOrchestrator(
        document_parser=parser,
        embedder=embedder,
        vector_store=vector_store,
        document_repo=repo,
        file_store=file_store,
        chunk_size=64,
        chunk_overlap=8,
    )


@pytest.mark.asyncio
async def test_ingest_full_pipeline(
    orchestrator: IngestionOrchestrator,
    parser: _FakeParser,
    embedder: _FakeEmbedder,
    vector_store: _FakeVectorStore,
    file_store: _FakeFileStore,
    repo: _MemoryDocumentRepository,
) -> None:
    content = b"hello ingestion"
    result = await orchestrator.ingest(
        IngestFile(content=content, filename="notes.txt"),
    )

    assert result.status == "indexed"
    assert result.skipped is False
    assert result.chunk_count > 0

    assert len(file_store.saved) == 1
    assert file_store.saved[0][0] == content
    assert len(parser.parsed_paths) == 1
    assert embedder.last_texts is not None
    assert len(embedder.last_texts) == result.chunk_count
    assert len(vector_store.upserted) == result.chunk_count

    doc = repo.find_by_hash(compute_file_hash(content))
    assert doc is not None
    assert doc.status == "indexed"
    assert doc.chunk_count == result.chunk_count
    stored_chunks = repo._chunks[result.document_id]
    assert len(stored_chunks) == result.chunk_count
    assert stored_chunks[0].chunk_index == 0
    assert stored_chunks[0].position_meta.get("page") == 1

    point = vector_store.upserted[0]
    assert point.payload["document_id"] == result.document_id
    assert point.payload["filename"] == "notes.txt"
    assert point.payload["content"] == stored_chunks[0].content


@pytest.mark.asyncio
async def test_delete_document(
    orchestrator: IngestionOrchestrator,
    vector_store: _FakeVectorStore,
    file_store: _FakeFileStore,
    repo: _MemoryDocumentRepository,
) -> None:
    result = await orchestrator.ingest(
        IngestFile(content=b"to delete", filename="remove.txt"),
    )
    orchestrator.delete_document(result.document_id)
    assert result.document_id in vector_store.deleted_documents
    assert repo.list_documents() == []
    assert file_store.deleted == [result.document_id]


@pytest.mark.asyncio
async def test_delete_document_not_found(orchestrator: IngestionOrchestrator) -> None:
    with pytest.raises(NotFoundError):
        orchestrator.delete_document("missing-id")


@pytest.mark.asyncio
async def test_ingest_skips_duplicate_indexed(
    orchestrator: IngestionOrchestrator,
    repo: _MemoryDocumentRepository,
    parser: _FakeParser,
    file_store: _FakeFileStore,
) -> None:
    content = b"duplicate"
    file_hash = compute_file_hash(content)
    doc_id = str(uuid.uuid4())
    repo.create_document(
        DocumentMeta(
            id=doc_id,
            filename="old.txt",
            file_type="txt",
            file_path="/fake/old.txt",
            file_hash=file_hash,
            status="indexed",
            chunk_count=5,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        ),
    )

    result = await orchestrator.ingest(
        IngestFile(content=content, filename="new.txt"),
    )

    assert result.skipped is True
    assert result.document_id == doc_id
    assert result.chunk_count == 5
    assert result.status == "indexed"
    assert parser.parsed_paths == []
    assert file_store.saved == []


@pytest.mark.asyncio
async def test_ingest_reindexes_failed_document(
    orchestrator: IngestionOrchestrator,
    repo: _MemoryDocumentRepository,
    vector_store: _FakeVectorStore,
) -> None:
    content = b"retry me"
    file_hash = compute_file_hash(content)
    doc_id = "failed-doc"
    repo.create_document(
        DocumentMeta(
            id=doc_id,
            filename="fail.txt",
            file_type="txt",
            file_path="/fake/fail.txt",
            file_hash=file_hash,
            status="failed",
            chunk_count=0,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        ),
    )

    result = await orchestrator.ingest(
        IngestFile(content=content, filename="fail.txt"),
    )

    assert result.document_id == doc_id
    assert result.status == "indexed"
    assert result.chunk_count > 0
    assert doc_id in vector_store.deleted_documents


@pytest.mark.asyncio
async def test_ingest_unsupported_format(orchestrator: IngestionOrchestrator) -> None:
    with pytest.raises(ValidationAppError):
        await orchestrator.ingest(
            IngestFile(content=b"x", filename="image.png"),
        )


@pytest.mark.asyncio
async def test_ingest_empty_content(orchestrator: IngestionOrchestrator) -> None:
    with pytest.raises(ValidationAppError):
        await orchestrator.ingest(IngestFile(content=b"", filename="a.txt"))


@pytest.mark.asyncio
async def test_ingest_no_text_after_parse(
    repo: _MemoryDocumentRepository,
    file_store: _FakeFileStore,
    embedder: _FakeEmbedder,
    vector_store: _FakeVectorStore,
) -> None:
    empty_parser = _FakeParser(segments=[])
    orchestrator = IngestionOrchestrator(
        document_parser=empty_parser,
        embedder=embedder,
        vector_store=vector_store,
        document_repo=repo,
        file_store=file_store,
    )
    with pytest.raises(ValidationAppError):
        await orchestrator.ingest(IngestFile(content=b"x", filename="empty.txt"))


def test_compute_file_hash_stable() -> None:
    assert compute_file_hash(b"abc") == compute_file_hash(b"abc")
    assert compute_file_hash(b"a") != compute_file_hash(b"b")


def test_chunk_segments_preserves_position_meta() -> None:
    segments = [
        ParsedSegment(text="A" * 100, position_meta={"page": 3}),
    ]
    chunks = chunk_segments(segments, chunk_size=40, chunk_overlap=5)
    assert len(chunks) >= 2
    assert all(chunk.position_meta.get("page") == 3 for chunk in chunks)


def test_di_wires_ingestion() -> None:
    reset_settings()
    reset_container()
    deps = create_dependencies()
    assert deps.ingestion is not None


def test_create_ingestion_orchestrator_factory(
    parser: _FakeParser,
    embedder: _FakeEmbedder,
    vector_store: _FakeVectorStore,
    repo: _MemoryDocumentRepository,
    file_store: _FakeFileStore,
) -> None:
    orch = create_ingestion_orchestrator(
        document_parser=parser,
        embedder=embedder,
        vector_store=vector_store,
        document_repo=repo,
        file_store=file_store,
        chunk_size=128,
        chunk_overlap=16,
    )
    assert orch._chunk_size == 128
    assert orch._chunk_overlap == 16
