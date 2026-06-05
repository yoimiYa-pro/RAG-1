"""IM24 near-duplicate document detection tests (offline fakes)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient

from app.orchestrators.ingestion import IngestionOrchestrator, create_ingestion_orchestrator
from app.schemas.types import (
    ChunkRecord,
    DocumentMeta,
    IngestFile,
    ParsedSegment,
    ScoredChunk,
    VectorPoint,
)
from app.services.near_duplicate import (
    VectorNearDuplicateDetector,
    create_near_duplicate_detector,
    representative_vector,
)

SIMILAR_DOC_ID = "doc-existing"
HIGH_SCORE = 0.97


class _MemoryDocumentRepository:
    def __init__(self, *, existing: DocumentMeta | None = None) -> None:
        self._documents: dict[str, DocumentMeta] = {}
        self._chunks: dict[str, list[ChunkRecord]] = {}
        if existing is not None:
            self._documents[existing.id] = existing

    def create_document(self, meta: DocumentMeta) -> str:
        self._documents[meta.id] = meta
        self._chunks.setdefault(meta.id, [])
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        self._documents[document_id].chunk_count = len(chunks)
        self._chunks[document_id] = chunks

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

    def delete_document(self, document_id: str) -> None:
        self._documents.pop(document_id, None)
        self._chunks.pop(document_id, None)


class _FakeFileStore:
    def save(self, content: bytes, filename: str, document_id: str) -> str:
        return f"/fake/{document_id}/{filename}"

    def get_path(self, document_id: str) -> str:
        return f"/fake/{document_id}/file.txt"

    def delete(self, document_id: str) -> None:
        pass


class _FakeParser:
    def supports(self, filename: str) -> bool:
        return filename.endswith(".txt")

    def parse(self, file_path: str) -> list[ParsedSegment]:
        del file_path
        return [ParsedSegment(text="单段正文用于近似重复检测。" * 20, position_meta={"page": 1})]


class _FakeEmbedder:
    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        del texts
        return [[1.0, 0.0, 0.0, 0.0]]

    def embed_query(self, text: str) -> list[float]:
        del text
        return [1.0, 0.0, 0.0, 0.0]


class _FakeVectorStore:
    def __init__(self, *, hits: list[ScoredChunk] | None = None) -> None:
        self.upserted: list[VectorPoint] = []
        self._hits = hits or []

    def upsert(self, points: list[VectorPoint]) -> None:
        self.upserted.extend(points)

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        del query_vector, top_k, filter, sparse_vector
        return list(self._hits)

    def delete_by_document(self, document_id: str) -> None:
        del document_id

    def update_payload_by_document(
        self,
        document_id: str,
        payload_patch: dict[str, Any],
    ) -> None:
        del document_id, payload_patch


def _existing_similar_doc() -> DocumentMeta:
    return DocumentMeta(
        id=SIMILAR_DOC_ID,
        filename="已有文档.txt",
        file_type="txt",
        file_path="/fake/existing.txt",
        file_hash="hash-existing",
        status="indexed",
        chunk_count=1,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


def test_representative_vector_uses_first_chunk() -> None:
    assert representative_vector([[1.0, 2.0], [3.0, 4.0]]) == [1.0, 2.0]
    assert representative_vector([]) is None


def test_detector_emits_warning_when_similarity_high() -> None:
    repo = _MemoryDocumentRepository(existing=_existing_similar_doc())
    hits = [
        ScoredChunk(
            chunk_id="c-self",
            document_id="doc-new",
            content="self",
            score=0.99,
        ),
        ScoredChunk(
            chunk_id="c-other",
            document_id=SIMILAR_DOC_ID,
            content="other",
            score=HIGH_SCORE,
            filename="已有文档.txt",
        ),
    ]
    detector = VectorNearDuplicateDetector(
        vector_store=_FakeVectorStore(hits=hits),
        document_repo=repo,
        similarity_threshold=0.92,
    )
    warnings = detector.check(document_id="doc-new", vectors=[[1.0, 0.0]])
    assert len(warnings) == 1
    assert warnings[0].code == "near_duplicate"
    assert warnings[0].similar_document_id == SIMILAR_DOC_ID
    assert warnings[0].similar_filename == "已有文档.txt"
    assert warnings[0].similarity_score == HIGH_SCORE
    assert "近似重复" in warnings[0].message


def test_detector_skips_when_below_threshold() -> None:
    hits = [
        ScoredChunk(
            chunk_id="c-other",
            document_id=SIMILAR_DOC_ID,
            content="other",
            score=0.5,
        ),
    ]
    detector = VectorNearDuplicateDetector(
        vector_store=_FakeVectorStore(hits=hits),
        document_repo=_MemoryDocumentRepository(),
        similarity_threshold=0.92,
    )
    assert detector.check(document_id="doc-new", vectors=[[1.0]]) == []


def test_create_near_duplicate_detector_noop_when_disabled() -> None:
    detector = create_near_duplicate_detector(
        enabled=False,
        vector_store=_FakeVectorStore(),
        document_repo=_MemoryDocumentRepository(),
        similarity_threshold=0.92,
    )
    assert detector.check(document_id="x", vectors=[[1.0]]) == []


@pytest.mark.asyncio
async def test_ingest_returns_warnings_when_enabled() -> None:
    existing = _existing_similar_doc()
    repo = _MemoryDocumentRepository(existing=existing)
    hits = [
        ScoredChunk(
            chunk_id="c-other",
            document_id=SIMILAR_DOC_ID,
            content="other",
            score=HIGH_SCORE,
            filename=existing.filename,
        ),
    ]
    detector = VectorNearDuplicateDetector(
        vector_store=_FakeVectorStore(hits=hits),
        document_repo=repo,
        similarity_threshold=0.92,
    )
    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(hits=hits),
        document_repo=repo,
        file_store=_FakeFileStore(),
        near_duplicate_detector=detector,
    )
    result = await orchestrator.ingest(
        IngestFile(content=b"new content", filename="new.txt"),
    )
    assert result.status == "indexed"
    assert len(result.warnings) == 1
    assert result.warnings[0].similar_document_id == SIMILAR_DOC_ID


@pytest.mark.asyncio
async def test_ingest_no_warnings_when_detector_disabled() -> None:
    repo = _MemoryDocumentRepository(existing=_existing_similar_doc())
    orchestrator = IngestionOrchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=repo,
        file_store=_FakeFileStore(),
        near_duplicate_detector=None,
    )
    result = await orchestrator.ingest(
        IngestFile(content=b"unique bytes", filename="solo.txt"),
    )
    assert result.warnings == []


@pytest.mark.asyncio
async def test_features_endpoint_exposes_near_duplicate_flag(client: AsyncClient) -> None:
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    assert response.json()["near_duplicate_detection_enabled"] is False
