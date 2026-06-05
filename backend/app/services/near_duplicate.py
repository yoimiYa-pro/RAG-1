"""Vector-based near-duplicate detection after ingest (IM24)."""

from __future__ import annotations

import logging

from app.config import Settings, get_settings
from app.interfaces.near_duplicate import INearDuplicateDetector
from app.interfaces.repository import IDocumentRepository
from app.interfaces.vector_store import IVectorStore
from app.schemas.types import IngestWarning, ScoredChunk

logger = logging.getLogger("rag_kb")

_SEARCH_TOP_K = 5


def representative_vector(vectors: list[list[float]]) -> list[float] | None:
    """Return the first chunk embedding as the document representative (IM24 v1)."""
    if not vectors:
        return None
    return list(vectors[0])


def _best_foreign_hit(
    hits: list[ScoredChunk],
    *,
    document_id: str,
) -> ScoredChunk | None:
    best: ScoredChunk | None = None
    for hit in hits:
        if hit.document_id == document_id:
            continue
        if best is None or hit.score > best.score:
            best = hit
    return best


class VectorNearDuplicateDetector:
    """Compare ingest vectors against the vector index (non-blocking)."""

    def __init__(
        self,
        *,
        vector_store: IVectorStore,
        document_repo: IDocumentRepository,
        similarity_threshold: float,
    ) -> None:
        self._vector_store = vector_store
        self._document_repo = document_repo
        self._similarity_threshold = similarity_threshold

    def check(
        self,
        *,
        document_id: str,
        vectors: list[list[float]],
    ) -> list[IngestWarning]:
        query_vector = representative_vector(vectors)
        if query_vector is None:
            return []
        try:
            hits = self._vector_store.search(query_vector, _SEARCH_TOP_K)
        except Exception:
            logger.warning(
                "near duplicate search failed document_id=%s",
                document_id,
                exc_info=True,
            )
            return []
        best = _best_foreign_hit(hits, document_id=document_id)
        if best is None or best.score < self._similarity_threshold:
            return []
        similar_filename: str | None = None
        try:
            meta = self._document_repo.get_document(best.document_id)
            if meta is not None:
                similar_filename = meta.filename
        except Exception:
            logger.debug(
                "could not load similar document meta document_id=%s",
                best.document_id,
                exc_info=True,
            )
        label = similar_filename or best.document_id
        message = (
            f"检测到与库内文档「{label}」高度相似（相似度 {best.score:.2f}），"
            "可能为近似重复，请确认是否需要保留两份。"
        )
        return [
            IngestWarning(
                code="near_duplicate",
                message=message,
                similar_document_id=best.document_id,
                similar_filename=similar_filename,
                similarity_score=best.score,
            ),
        ]


class _NoopNearDuplicateDetector:
    def check(
        self,
        *,
        document_id: str,
        vectors: list[list[float]],
    ) -> list[IngestWarning]:
        del document_id, vectors
        return []


def create_near_duplicate_detector(
    *,
    enabled: bool,
    vector_store: IVectorStore,
    document_repo: IDocumentRepository,
    similarity_threshold: float,
) -> INearDuplicateDetector:
    """Build detector or no-op when IM24 is disabled."""
    if not enabled:
        return _NoopNearDuplicateDetector()
    return VectorNearDuplicateDetector(
        vector_store=vector_store,
        document_repo=document_repo,
        similarity_threshold=similarity_threshold,
    )


def create_near_duplicate_detector_from_settings(
    *,
    vector_store: IVectorStore,
    document_repo: IDocumentRepository,
    settings: Settings | None = None,
) -> INearDuplicateDetector:
    """Factory using application settings."""
    cfg = settings or get_settings()
    return create_near_duplicate_detector(
        enabled=cfg.near_duplicate_detection_enabled,
        vector_store=vector_store,
        document_repo=document_repo,
        similarity_threshold=cfg.near_duplicate_similarity_threshold,
    )
