"""Qdrant implementation of IVectorStore (M10)."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    PointStruct,
    ScoredPoint,
    VectorParams,
)

from app.schemas.types import ScoredChunk, VectorPoint

logger = logging.getLogger(__name__)

COLLECTION_NAME = "kb_chunks"
VECTOR_DIM = 1024
_CHUNK_ID_NAMESPACE = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")


def chunk_id_to_point_id(chunk_id: str) -> str:
    """Map chunk_id to a Qdrant-compatible point id while keeping chunk_id in payload."""
    return str(uuid.uuid5(_CHUNK_ID_NAMESPACE, chunk_id))


def _build_query_filter(filter_dict: dict[str, Any] | None) -> Filter | None:
    if not filter_dict:
        return None
    scope_keys = ("document_ids", "tags", "kb_ids")
    if any(key in filter_dict for key in scope_keys):
        must: list[FieldCondition] = []
        document_ids = filter_dict.get("document_ids")
        if isinstance(document_ids, list) and document_ids:
            must.append(
                FieldCondition(
                    key="document_id",
                    match=MatchAny(any=[str(item) for item in document_ids]),
                )
            )
        tags = filter_dict.get("tags")
        if isinstance(tags, list) and tags:
            must.append(
                FieldCondition(
                    key="tags",
                    match=MatchAny(any=[str(item) for item in tags]),
                )
            )
        kb_ids = filter_dict.get("kb_ids")
        if isinstance(kb_ids, list) and kb_ids:
            must.append(
                FieldCondition(
                    key="kb_id",
                    match=MatchAny(any=[str(item) for item in kb_ids]),
                )
            )
        return Filter(must=list(must)) if must else None
    conditions: Sequence[FieldCondition] = [
        FieldCondition(key=key, match=MatchValue(value=value)) for key, value in filter_dict.items()
    ]
    return Filter(must=list(conditions))


def _scored_point_to_chunk(point: ScoredPoint) -> ScoredChunk:
    payload = point.payload or {}
    chunk_id = str(payload.get("chunk_id", point.id))
    position_meta = payload.get("position_meta", {})
    if not isinstance(position_meta, dict):
        position_meta = {}
    return ScoredChunk(
        chunk_id=chunk_id,
        document_id=str(payload.get("document_id", "")),
        content=str(payload.get("content", "")),
        score=float(point.score),
        filename=payload.get("filename"),
        position_meta=position_meta,
    )


class QdrantVectorStore:
    """Vector store backed by Qdrant collection ``kb_chunks``."""

    def __init__(
        self,
        client: QdrantClient | None = None,
        *,
        url: str = "http://localhost:6333",
        collection_name: str = COLLECTION_NAME,
        vector_dim: int = VECTOR_DIM,
    ) -> None:
        if client is not None:
            self._client = client
        elif url == ":memory:":
            self._client = QdrantClient(location=":memory:")
        else:
            self._client = QdrantClient(url=url)
        self._collection = collection_name
        self._vector_dim = vector_dim
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        if self._client.collection_exists(self._collection):
            return
        self._client.create_collection(
            collection_name=self._collection,
            vectors_config=VectorParams(size=self._vector_dim, distance=Distance.COSINE),
        )

    def ping(self) -> None:
        """Verify Qdrant connectivity (readiness probe)."""
        self._client.get_collections()

    def upsert(self, points: list[VectorPoint]) -> None:
        if not points:
            return
        qdrant_points = [
            PointStruct(
                id=chunk_id_to_point_id(point.id),
                vector=point.vector,
                payload=self._normalize_payload(point.id, point.payload),
            )
            for point in points
        ]
        self._client.upsert(collection_name=self._collection, points=qdrant_points)

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        if sparse_vector:
            logger.debug(
                "sparse_vector provided but collection has no sparse config; dense-only search"
            )
        response = self._client.query_points(
            collection_name=self._collection,
            query=query_vector,
            query_filter=_build_query_filter(filter),
            limit=top_k,
        )
        return [_scored_point_to_chunk(point) for point in response.points]

    def delete_by_document(self, document_id: str) -> None:
        self._client.delete(
            collection_name=self._collection,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="document_id",
                        match=MatchValue(value=document_id),
                    )
                ]
            ),
        )

    def update_payload_by_document(
        self,
        document_id: str,
        payload_patch: dict[str, Any],
    ) -> None:
        if not payload_patch:
            return
        self._client.set_payload(
            collection_name=self._collection,
            payload=payload_patch,
            points=Filter(
                must=[
                    FieldCondition(
                        key="document_id",
                        match=MatchValue(value=document_id),
                    )
                ]
            ),
        )

    @staticmethod
    def _normalize_payload(chunk_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        normalized = dict(payload)
        normalized.setdefault("chunk_id", chunk_id)
        return normalized
