"""M10 Qdrant vector store tests."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from qdrant_client.models import ScoredPoint

from app.config import reset_settings
from app.dependencies import get_container, reset_container
from app.interfaces import IVectorStore
from app.schemas.types import VectorPoint
from app.services.vector_qdrant import (
    COLLECTION_NAME,
    VECTOR_DIM,
    QdrantVectorStore,
    chunk_id_to_point_id,
)


def _unit_vector(dim: int = VECTOR_DIM, index: int = 0) -> list[float]:
    vector = [0.0] * dim
    vector[index] = 1.0
    return vector


@pytest.fixture
def mock_client() -> MagicMock:
    client = MagicMock()
    client.collection_exists.return_value = True
    return client


@pytest.fixture
def store(mock_client: MagicMock) -> QdrantVectorStore:
    return QdrantVectorStore(client=mock_client)


def test_chunk_id_to_point_id_is_deterministic() -> None:
    assert chunk_id_to_point_id("chunk-1") == chunk_id_to_point_id("chunk-1")
    assert chunk_id_to_point_id("chunk-1") != chunk_id_to_point_id("chunk-2")


def test_ensure_collection_creates_when_missing(mock_client: MagicMock) -> None:
    mock_client.collection_exists.return_value = False
    QdrantVectorStore(client=mock_client)
    mock_client.create_collection.assert_called_once()
    args, kwargs = mock_client.create_collection.call_args
    assert kwargs["collection_name"] == COLLECTION_NAME
    assert kwargs["vectors_config"].size == VECTOR_DIM


def test_ensure_collection_skips_when_exists(mock_client: MagicMock) -> None:
    QdrantVectorStore(client=mock_client)
    mock_client.create_collection.assert_not_called()


def test_upsert_empty_is_noop(store: QdrantVectorStore, mock_client: MagicMock) -> None:
    store.upsert([])
    mock_client.upsert.assert_not_called()


def test_upsert_maps_chunk_id_and_payload(store: QdrantVectorStore, mock_client: MagicMock) -> None:
    store.upsert(
        [
            VectorPoint(
                id="chunk-1",
                vector=_unit_vector(),
                payload={
                    "document_id": "doc-1",
                    "filename": "a.pdf",
                    "position_meta": {"page": 1},
                    "content": "hello",
                },
            )
        ]
    )
    mock_client.upsert.assert_called_once()
    points = mock_client.upsert.call_args.kwargs["points"]
    assert len(points) == 1
    assert points[0].id == chunk_id_to_point_id("chunk-1")
    assert points[0].payload["chunk_id"] == "chunk-1"
    assert points[0].payload["document_id"] == "doc-1"
    assert points[0].payload["content"] == "hello"


def test_search_returns_scored_chunks(store: QdrantVectorStore, mock_client: MagicMock) -> None:
    mock_client.query_points.return_value = MagicMock(
        points=[
            ScoredPoint(
                id=chunk_id_to_point_id("chunk-2"),
                version=0,
                score=0.92,
                payload={
                    "chunk_id": "chunk-2",
                    "document_id": "doc-2",
                    "content": "world",
                    "filename": "b.txt",
                    "position_meta": {"line": 3},
                },
                vector=None,
            )
        ]
    )
    results = store.search(_unit_vector(), top_k=3, filter={"document_id": "doc-2"})
    assert len(results) == 1
    assert results[0].chunk_id == "chunk-2"
    assert results[0].document_id == "doc-2"
    assert results[0].content == "world"
    assert results[0].score == pytest.approx(0.92)
    assert results[0].filename == "b.txt"
    assert results[0].position_meta == {"line": 3}
    mock_client.query_points.assert_called_once()
    call_kwargs = mock_client.query_points.call_args.kwargs
    assert call_kwargs["limit"] == 3
    assert call_kwargs["query_filter"] is not None


def test_search_without_filter(store: QdrantVectorStore, mock_client: MagicMock) -> None:
    mock_client.query_points.return_value = MagicMock(points=[])
    assert store.search(_unit_vector(), top_k=1) == []
    assert mock_client.query_points.call_args.kwargs["query_filter"] is None


def test_search_falls_back_when_payload_missing_chunk_id(
    store: QdrantVectorStore,
    mock_client: MagicMock,
) -> None:
    point_id = chunk_id_to_point_id("fallback-chunk")
    mock_client.query_points.return_value = MagicMock(
        points=[
            ScoredPoint(
                id=point_id,
                version=0,
                score=0.5,
                payload={"document_id": "doc-x", "content": "x"},
                vector=None,
            )
        ]
    )
    results = store.search(_unit_vector(), top_k=1)
    assert results[0].chunk_id == point_id


def test_search_handles_non_dict_position_meta(
    store: QdrantVectorStore,
    mock_client: MagicMock,
) -> None:
    mock_client.query_points.return_value = MagicMock(
        points=[
            ScoredPoint(
                id=chunk_id_to_point_id("c"),
                version=0,
                score=0.1,
                payload={
                    "chunk_id": "c",
                    "document_id": "d",
                    "content": "t",
                    "position_meta": "bad",
                },
                vector=None,
            )
        ]
    )
    assert store.search(_unit_vector(), top_k=1)[0].position_meta == {}


def test_delete_by_document_uses_payload_filter(
    store: QdrantVectorStore,
    mock_client: MagicMock,
) -> None:
    store.delete_by_document("doc-del")
    mock_client.delete.assert_called_once()
    selector = mock_client.delete.call_args.kwargs["points_selector"]
    assert selector.must[0].key == "document_id"
    assert selector.must[0].match.value == "doc-del"


def test_runtime_checkable_protocol(store: QdrantVectorStore) -> None:
    assert isinstance(store, IVectorStore)


def test_di_wires_vector_store(monkeypatch: pytest.MonkeyPatch) -> None:
    mock_client = MagicMock()
    mock_client.collection_exists.return_value = True

    def factory(*_args: Any, **_kwargs: Any) -> MagicMock:
        return mock_client

    monkeypatch.setattr(
        "app.dependencies.QdrantVectorStore",
        lambda **kwargs: QdrantVectorStore(client=mock_client, **kwargs),
    )
    reset_settings()
    reset_container()
    container = get_container()
    assert container.vector_store is not None
    assert isinstance(container.vector_store, QdrantVectorStore)


@pytest.mark.asyncio
async def test_health_reports_vector_store_wired(
    client: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from httpx import AsyncClient

    mock_client = MagicMock()
    mock_client.collection_exists.return_value = True
    monkeypatch.setattr(
        "app.dependencies.QdrantVectorStore",
        lambda **kwargs: QdrantVectorStore(client=mock_client, **kwargs),
    )
    reset_settings()
    get_container()

    assert isinstance(client, AsyncClient)
    response = await client.get("/health")
    body = response.json()
    assert body["services_wired"]["vector_store"] is True


def test_upsert_search_delete_in_memory(qdrant_memory: QdrantVectorStore) -> None:
    """Full upsert/search/delete flow against in-memory Qdrant (``qdrant_memory`` fixture)."""
    store = qdrant_memory
    vector = _unit_vector()
    store.upsert(
        [
            VectorPoint(
                id="int-chunk-1",
                vector=vector,
                payload={
                    "document_id": "int-doc-1",
                    "filename": "int.pdf",
                    "position_meta": {"page": 2},
                    "content": "integration text",
                },
            ),
            VectorPoint(
                id="int-chunk-2",
                vector=_unit_vector(index=1),
                payload={
                    "document_id": "int-doc-2",
                    "filename": "other.pdf",
                    "content": "other doc",
                },
            ),
        ]
    )
    hits = store.search(vector, top_k=5)
    assert len(hits) >= 1
    assert hits[0].chunk_id == "int-chunk-1"
    assert hits[0].document_id == "int-doc-1"
    assert hits[0].content == "integration text"

    filtered = store.search(vector, top_k=5, filter={"document_id": "int-doc-1"})
    assert all(hit.document_id == "int-doc-1" for hit in filtered)

    store.delete_by_document("int-doc-1")
    after_delete = store.search(vector, top_k=5, filter={"document_id": "int-doc-1"})
    assert after_delete == []

    remaining = store.search(_unit_vector(index=1), top_k=5)
    assert any(hit.document_id == "int-doc-2" for hit in remaining)


@pytest.mark.integration
def test_qdrant_service_upsert_and_search(qdrant_service: QdrantVectorStore) -> None:
    """Round-trip against a real Qdrant instance (``pytest -m integration``)."""
    vector = _unit_vector()
    store = qdrant_service
    doc_id = "svc-doc-integration"
    store.delete_by_document(doc_id)
    store.upsert(
        [
            VectorPoint(
                id="svc-chunk-1",
                vector=vector,
                payload={
                    "document_id": doc_id,
                    "filename": "svc.pdf",
                    "position_meta": {},
                    "content": "service integration",
                },
            ),
        ]
    )
    hits = store.search(vector, top_k=3, filter={"document_id": doc_id})
    assert any(hit.chunk_id == "svc-chunk-1" for hit in hits)
    store.delete_by_document(doc_id)
