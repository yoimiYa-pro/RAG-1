"""R1 natural language search tests (offline fakes)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.api.deps import get_search
from app.exceptions import ValidationAppError
from app.main import app
from app.orchestrators.search import SearchOrchestrator, create_search_orchestrator
from app.schemas.types import ScoredChunk


class _FakeRetrieval:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        score_threshold: float | None = None,
        filter: dict | None = None,
    ) -> list[ScoredChunk]:
        self.queries.append(query)
        return [
            ScoredChunk(
                chunk_id="c1",
                document_id="doc-1",
                content="片段一",
                score=0.9,
                position_meta={"page": 1},
            ),
        ]


class _FakeDocumentRepo:
    def create_document(self, meta: object) -> str:
        return "x"

    def add_chunks(self, document_id: str, chunks: list[object]) -> None:
        pass

    def get_chunk(self, chunk_id: str) -> object:
        return None

    def list_documents(self) -> list[object]:
        from datetime import UTC, datetime

        from app.schemas.types import DocumentMeta

        return [
            DocumentMeta(
                id="doc-1",
                filename="a.pdf",
                file_type="pdf",
                file_path="/a.pdf",
                file_hash="h",
                status="indexed",
                chunk_count=1,
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            ),
        ]

    def get_document(self, document_id: str) -> object:
        from app.schemas.types import DocumentMeta

        for doc in self.list_documents():
            if isinstance(doc, DocumentMeta) and doc.id == document_id:
                return doc
        return None

    def find_by_hash(self, file_hash: str) -> object:
        return None

    def update_document(self, meta: object) -> None:
        pass

    def clear_chunks(self, document_id: str) -> None:
        pass

    def delete_document(self, document_id: str) -> None:
        pass


@pytest.fixture
def search_orchestrator() -> SearchOrchestrator:
    return create_search_orchestrator(
        retrieval=_FakeRetrieval(),  # type: ignore[arg-type]
        document_repo=_FakeDocumentRepo(),  # type: ignore[arg-type]
        top_k=3,
    )


def test_search_returns_enriched_chunks(search_orchestrator: SearchOrchestrator) -> None:
    chunks = search_orchestrator.search("关键词")
    assert len(chunks) == 1
    assert chunks[0].filename == "a.pdf"
    assert chunks[0].content == "片段一"


def test_search_empty_query_raises(search_orchestrator: SearchOrchestrator) -> None:
    with pytest.raises(ValidationAppError):
        search_orchestrator.search("   ")


@pytest.mark.asyncio
async def test_post_search_api(client: AsyncClient) -> None:
    fake = create_search_orchestrator(
        retrieval=_FakeRetrieval(),  # type: ignore[arg-type]
        document_repo=_FakeDocumentRepo(),  # type: ignore[arg-type]
    )
    app.dependency_overrides[get_search] = lambda: fake
    try:
        resp = await client.post("/api/search", json={"query": "测试"})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["fragments"]) == 1
        assert data["fragments"][0]["filename"] == "a.pdf"
        assert data["fragments"][0]["chunk_id"] == "c1"
    finally:
        app.dependency_overrides.pop(get_search, None)
