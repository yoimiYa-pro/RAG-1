"""M0 foundation: interfaces, types, and DI skeleton tests."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.dependencies import AppDependencies, create_dependencies, get_container, reset_container
from app.interfaces import (
    IDocumentParser,
    IDocumentRepository,
    IEmbedder,
    IFileStore,
    ILLMClient,
    ISessionRepository,
    IVectorStore,
)
from app.schemas.types import (
    ChatMessage,
    ChunkRecord,
    DocumentMeta,
    MessageRecord,
    ParsedSegment,
    ScoredChunk,
    SessionMeta,
    VectorPoint,
)


class _FakeEmbedder:
    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(i)] * 4 for i, _ in enumerate(texts)]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


def test_shared_types_roundtrip() -> None:
    now = datetime.now(tz=UTC)
    meta = DocumentMeta(
        id="doc-1",
        filename="a.pdf",
        file_type="pdf",
        file_path="/tmp/a.pdf",
        file_hash="abc",
        status="indexed",
        chunk_count=3,
        created_at=now,
        updated_at=now,
    )
    assert meta.chunk_count == 3

    point = VectorPoint(id="c1", vector=[0.1, 0.2], payload={"document_id": "doc-1"})
    chunk = ScoredChunk(
        chunk_id="c1",
        document_id="doc-1",
        content="hello",
        score=0.95,
        filename="a.pdf",
        position_meta={"page": 1},
    )
    assert chunk.score == 0.95
    assert point.payload["document_id"] == "doc-1"

    segment = ParsedSegment(text="para", position_meta={"paragraph": 1})
    msg = ChatMessage(role="user", content="hi")
    record = ChunkRecord(
        id="c1",
        document_id="doc-1",
        chunk_index=0,
        content="hello",
        position_meta={"page": 1},
    )
    session = SessionMeta(id="s1", title="test")
    message = MessageRecord(
        id="m1",
        session_id="s1",
        role="user",
        content="hello",
    )
    assert segment.text == "para"
    assert msg.role == "user"
    assert record.chunk_index == 0
    assert session.title == "test"
    assert message.role == "user"


def test_interfaces_importable() -> None:
    assert IEmbedder is not None
    assert IVectorStore is not None
    assert ILLMClient is not None
    assert IDocumentParser is not None
    assert IDocumentRepository is not None
    assert ISessionRepository is not None
    assert IFileStore is not None


def test_runtime_checkable_embedder() -> None:
    fake = _FakeEmbedder()
    assert isinstance(fake, IEmbedder)
    assert fake.dim == 4
    assert len(fake.embed_query("q")) == 4
    assert len(fake.embed_documents(["a", "b"])) == 2


def test_di_container_defaults() -> None:
    reset_container()
    deps = create_dependencies()
    assert isinstance(deps, AppDependencies)
    assert deps.embedder is not None
    assert deps.vector_store is not None

    container = get_container()
    assert container is get_container()


def test_app_dependencies_dataclass() -> None:
    deps = AppDependencies(embedder=_FakeEmbedder())
    assert deps.embedder is not None
    assert deps.embedder.dim == 4


@pytest.mark.asyncio
async def test_app_lifespan() -> None:
    from app.main import app

    async with app.router.lifespan_context(app):
        container = get_container()
        assert container is not None


@pytest.mark.asyncio
async def test_health_endpoint(client: object) -> None:
    from httpx import AsyncClient

    assert isinstance(client, AsyncClient)
    response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "services_wired" in body
    assert body["services_wired"]["embedder"] is True
    assert body["services_wired"]["vector_store"] is True
