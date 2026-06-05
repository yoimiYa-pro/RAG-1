"""IM21: multi knowledge base, tags, and scoped retrieval (offline)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from httpx import AsyncClient

from app.config import reset_settings
from app.dependencies import reset_container
from app.main import app
from app.orchestrators.ingestion import create_ingestion_orchestrator
from app.orchestrators.rag_qa import create_rag_qa_orchestrator
from app.orchestrators.search import create_search_orchestrator
from app.repositories.database import _migrate_multi_kb, create_engine_from_url
from app.repositories.kb_repo import SqlKnowledgeBaseRepository
from app.schemas.types import (
    DocumentMeta,
    IngestFile,
    KnowledgeBaseMeta,
    ParsedSegment,
    ScoredChunk,
    VectorPoint,
)
from app.services.retrieval import RetrievalService
from app.services.search_scope import (
    DefaultSearchScopeFilterBuilder,
    normalize_scope_list,
    parse_tags_form,
)
from app.services.vector_qdrant import _build_query_filter
from tests.test_m4_rag_qa import _MemoryDocumentRepository, _MemorySessionRepository
from tests.test_r1_search import _FakeDocumentRepo


def test_filter_builder_kb_ids_only() -> None:
    builder = DefaultSearchScopeFilterBuilder()
    assert builder.build_filter(None, None, ["kb-a", "kb-b"]) == {
        "kb_ids": ["kb-a", "kb-b"],
    }


def test_filter_builder_combined_with_kb() -> None:
    builder = DefaultSearchScopeFilterBuilder()
    assert builder.build_filter(["doc-1"], ["tag-a"], ["kb-1"]) == {
        "document_ids": ["doc-1"],
        "tags": ["tag-a"],
        "kb_ids": ["kb-1"],
    }


class _KbMemoryRepo:
    def __init__(self) -> None:
        self._kbs: dict[str, KnowledgeBaseMeta] = {
            "default": KnowledgeBaseMeta(id="default", name="默认"),
            "finance": KnowledgeBaseMeta(id="finance", name="财务"),
        }

    def list_knowledge_bases(self) -> list[KnowledgeBaseMeta]:
        return list(self._kbs.values())

    def get_knowledge_base(self, kb_id: str) -> KnowledgeBaseMeta | None:
        return self._kbs.get(kb_id)

    def create_knowledge_base(self, meta: KnowledgeBaseMeta) -> str:
        self._kbs[meta.id] = meta
        return meta.id

    def update_knowledge_base(self, meta: KnowledgeBaseMeta) -> None:
        self._kbs[meta.id] = meta

    def delete_knowledge_base(self, kb_id: str) -> None:
        self._kbs.pop(kb_id, None)

    def count_documents(self, kb_id: str) -> int:
        return 0


class _FilterTrackingVectorStore:
    def __init__(self) -> None:
        self.last_filter: dict[str, Any] | None = None
        self.points: list[VectorPoint] = []

    def upsert(self, points: list[VectorPoint]) -> None:
        self.points.extend(points)

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        _ = query_vector, top_k, sparse_vector
        self.last_filter = filter
        return [
            ScoredChunk(
                chunk_id="c1",
                document_id="d1",
                content="hit",
                score=0.9,
            ),
        ]

    def delete_by_document(self, document_id: str) -> None:
        self.points = [
            p for p in self.points if p.payload.get("document_id") != document_id
        ]

    def update_payload_by_document(
        self,
        document_id: str,
        payload_patch: dict[str, Any],
    ) -> None:
        for point in self.points:
            if point.payload.get("document_id") == document_id:
                point.payload.update(payload_patch)


class _FakeEmbedder:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] * 1024 for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0] * 1024


class _FakeParser:
    def supports(self, filename: str) -> bool:
        return True

    def parse(self, file_path: str) -> list[ParsedSegment]:
        return [ParsedSegment(text="内容", position_meta={})]


@pytest.mark.asyncio
async def test_ingest_writes_kb_payload_when_enabled(tmp_path: object) -> None:
    from pathlib import Path

    base = Path(str(tmp_path))
    repo = _MemoryDocumentRepository()
    vector = _FilterTrackingVectorStore()
    kb_repo = _KbMemoryRepo()

    class _FileStore:
        def save(self, content: bytes, filename: str, document_id: str) -> str:
            path = base / f"{document_id}.md"
            path.write_bytes(content)
            return str(path)

        def get_path(self, document_id: str) -> str:
            return str(base / f"{document_id}.md")

        def delete(self, document_id: str) -> None:
            path = base / f"{document_id}.md"
            if path.exists():
                path.unlink()

    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(),  # type: ignore[arg-type]
        embedder=_FakeEmbedder(),  # type: ignore[arg-type]
        vector_store=vector,  # type: ignore[arg-type]
        document_repo=repo,  # type: ignore[arg-type]
        file_store=_FileStore(),  # type: ignore[arg-type]
        multi_kb_enabled=True,
        kb_repo=kb_repo,  # type: ignore[arg-type]
    )
    result = await orchestrator.ingest(
        IngestFile(
            content=b"# doc",
            filename="a.md",
            kb_id="finance",
            tags=["report", "2024"],
        ),
    )
    assert result.status == "indexed"
    assert vector.points
    payload = vector.points[0].payload
    assert payload.get("kb_id") == "finance"
    assert payload.get("tags") == ["report", "2024"]
    doc = repo.get_document(result.document_id)
    assert doc is not None
    assert doc.kb_id == "finance"
    assert doc.tags == ["report", "2024"]


@pytest.mark.asyncio
async def test_ingest_skips_kb_payload_when_disabled(tmp_path: object) -> None:
    from pathlib import Path

    base = Path(str(tmp_path))
    repo = _MemoryDocumentRepository()
    vector = _FilterTrackingVectorStore()

    class _FileStore:
        def save(self, content: bytes, filename: str, document_id: str) -> str:
            path = base / f"{document_id}.md"
            path.write_bytes(content)
            return str(path)

        def get_path(self, document_id: str) -> str:
            return str(base / f"{document_id}.md")

        def delete(self, document_id: str) -> None:
            pass

    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(),  # type: ignore[arg-type]
        embedder=_FakeEmbedder(),  # type: ignore[arg-type]
        vector_store=vector,  # type: ignore[arg-type]
        document_repo=repo,  # type: ignore[arg-type]
        file_store=_FileStore(),  # type: ignore[arg-type]
        multi_kb_enabled=False,
    )
    result = await orchestrator.ingest(
        IngestFile(content=b"text", filename="b.md", kb_id="finance", tags=["x"]),
    )
    assert result.status == "indexed"
    payload = vector.points[0].payload
    assert "kb_id" not in payload
    assert "tags" not in payload


class _FixedEmbedder:
    def embed_query(self, query: str) -> list[float]:
        _ = query
        return [1.0] * 1024

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] * 1024 for _ in texts]


class _TrackingRetrieval(RetrievalService):
    def __init__(self, store: _FilterTrackingVectorStore) -> None:
        super().__init__(_FixedEmbedder(), store, default_top_k=3)
        self.last_filter: dict[str, Any] | None = None

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        score_threshold: float | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        self.last_filter = filter
        return []


def test_search_orchestrator_applies_kb_scope_when_enabled() -> None:
    store = _FilterTrackingVectorStore()
    retrieval = RetrievalService(_FixedEmbedder(), store, default_top_k=3)
    orchestrator = create_search_orchestrator(
        retrieval=retrieval,
        document_repo=_FakeDocumentRepo(),  # type: ignore[arg-type]
        multi_kb_enabled=True,
    )
    orchestrator.search("关键词", kb_ids=["finance"])
    assert store.last_filter == {"kb_ids": ["finance"]}


def test_search_orchestrator_ignores_kb_when_disabled() -> None:
    store = _FilterTrackingVectorStore()
    retrieval = RetrievalService(_FixedEmbedder(), store, default_top_k=3)
    orchestrator = create_search_orchestrator(
        retrieval=retrieval,
        document_repo=_FakeDocumentRepo(),  # type: ignore[arg-type]
        multi_kb_enabled=False,
    )
    orchestrator.search("关键词", kb_ids=["finance"])
    assert store.last_filter is None


@pytest.mark.asyncio
async def test_rag_qa_passes_kb_filter_when_multi_kb_enabled() -> None:
    store = _FilterTrackingVectorStore()
    retrieval = _TrackingRetrieval(store)
    session_repo = _MemorySessionRepository()
    doc_repo = _MemoryDocumentRepository()
    from app.orchestrators.conversation import create_conversation_manager
    from tests.fakes import FakeLLM

    conversation = create_conversation_manager(session_repo=session_repo)
    session_id = session_repo.create_session("test")
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=FakeLLM(),  # type: ignore[arg-type]
        document_repo=doc_repo,
        multi_kb_enabled=True,
    )
    events = [
        event
        async for event in orchestrator.answer_stream(
            session_id,
            "问题",
            kb_ids=["finance"],
        )
    ]
    assert retrieval.last_filter == {"kb_ids": ["finance"]}
    assert any(event.event == "token" for event in events)


def test_normalize_scope_list_for_tags() -> None:
    assert normalize_scope_list([" a ", "a", "b"]) == ["a", "b"]


def test_parse_tags_form() -> None:
    assert parse_tags_form("a, b ,a") == ["a", "b"]
    assert parse_tags_form(None) == []


def test_build_query_filter_kb_ids() -> None:
    qfilter = _build_query_filter({"kb_ids": ["finance", "default"]})
    assert qfilter is not None
    assert len(qfilter.must) == 1


def test_sqlite_multi_kb_migration() -> None:
    engine = create_engine_from_url("sqlite:///:memory:")
    _migrate_multi_kb(engine)
    with engine.begin() as conn:
        from sqlalchemy import text

        kb_rows = conn.execute(text("SELECT id FROM knowledge_bases")).fetchall()
        assert ("default",) in kb_rows


def test_kb_repo_crud_memory_sqlite() -> None:
    from datetime import UTC, datetime

    from app.repositories.database import create_session_factory, init_database

    engine = create_engine_from_url("sqlite:///:memory:")
    init_database(engine)
    factory = create_session_factory(engine)
    repo = SqlKnowledgeBaseRepository(factory)
    now = datetime.now(UTC)
    repo.create_knowledge_base(
        KnowledgeBaseMeta(id="lab", name="实验室", created_at=now, updated_at=now),
    )
    listed = repo.list_knowledge_bases()
    assert any(item.id == "lab" for item in listed)
    repo.update_knowledge_base(
        KnowledgeBaseMeta(id="lab", name="研发实验室", created_at=now, updated_at=now),
    )
    assert repo.get_knowledge_base("lab") is not None
    assert repo.count_documents("lab") == 0
    from app.exceptions import AppError

    with pytest.raises(AppError):
        repo.delete_knowledge_base("default")


def test_vector_update_payload_by_document() -> None:
    store = _FilterTrackingVectorStore()
    store.upsert(
        [
            VectorPoint(
                id="c1",
                vector=[1.0] * 1024,
                payload={"document_id": "doc-1", "content": "a"},
            ),
        ],
    )
    store.update_payload_by_document("doc-1", {"kb_id": "finance", "tags": ["x"]})
    assert store.points[0].payload["kb_id"] == "finance"


@pytest.mark.asyncio
async def test_patch_document_disabled_returns_404(client: AsyncClient) -> None:
    resp = await client.patch(
        "/api/documents/any-id",
        json={"tags": ["a"]},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_patch_document_updates_indexed_doc(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    from app.api.deps import get_document_repo, get_kb_repo, get_vector_store

    monkeypatch.setenv("MULTI_KB_ENABLED", "true")
    reset_settings()
    reset_container()

    doc_repo = _MemoryDocumentRepository()
    kb_repo = _KbMemoryRepo()
    kb_repo.create_knowledge_base(KnowledgeBaseMeta(id="target", name="目标库"))
    vector = _FilterTrackingVectorStore()
    now = datetime.now(UTC)
    doc_id = "doc-patch-1"
    doc_repo.create_document(
        DocumentMeta(
            id=doc_id,
            filename="f.md",
            file_type="md",
            file_path="/tmp/f.md",
            file_hash="hash1",
            status="indexed",
            kb_id="default",
            tags=["old"],
            created_at=now,
            updated_at=now,
        ),
    )
    vector.upsert(
        [
            VectorPoint(
                id="chunk-1",
                vector=[1.0] * 1024,
                payload={"document_id": doc_id, "content": "x"},
            ),
        ],
    )
    app.dependency_overrides[get_document_repo] = lambda: doc_repo
    app.dependency_overrides[get_kb_repo] = lambda: kb_repo
    app.dependency_overrides[get_vector_store] = lambda: vector
    try:
        resp = await client.patch(
            f"/api/documents/{doc_id}",
            json={"kb_id": "target", "tags": ["new"]},
        )
        assert resp.status_code == 200
        assert resp.json()["tags"] == ["new"]
        assert vector.points[0].payload["kb_id"] == "target"
    finally:
        app.dependency_overrides.pop(get_document_repo, None)
        app.dependency_overrides.pop(get_kb_repo, None)
        app.dependency_overrides.pop(get_vector_store, None)
        monkeypatch.delenv("MULTI_KB_ENABLED", raising=False)
        reset_settings()
        reset_container()


@pytest.mark.asyncio
async def test_kb_api_validation_and_conflict(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MULTI_KB_ENABLED", "true")
    reset_settings()
    reset_container()
    bad = await client.post(
        "/api/knowledge-bases",
        json={"name": "x", "kb_id": "invalid id!"},
    )
    assert bad.status_code == 422
    dup_id = f"dup-kb-{uuid.uuid4().hex[:8]}"
    first = await client.post(
        "/api/knowledge-bases",
        json={"name": "重复", "kb_id": dup_id},
    )
    assert first.status_code == 200
    second = await client.post(
        "/api/knowledge-bases",
        json={"name": "重复2", "kb_id": dup_id},
    )
    assert second.status_code == 409
    monkeypatch.delenv("MULTI_KB_ENABLED", raising=False)
    reset_settings()
    reset_container()


@pytest.mark.asyncio
async def test_knowledge_base_api_crud(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MULTI_KB_ENABLED", "true")
    reset_settings()
    reset_container()

    create_resp = await client.post(
        "/api/knowledge-bases",
        json={"name": "研发库", "kb_id": "rnd"},
    )
    assert create_resp.status_code == 200
    assert create_resp.json()["kb_id"] == "rnd"

    list_resp = await client.get("/api/knowledge-bases")
    assert list_resp.status_code == 200
    ids = {item["kb_id"] for item in list_resp.json()}
    assert "default" in ids
    assert "rnd" in ids

    patch_resp = await client.patch(
        "/api/knowledge-bases/rnd",
        json={"name": "研发知识库"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "研发知识库"

    delete_resp = await client.delete("/api/knowledge-bases/rnd")
    assert delete_resp.status_code == 200
    assert delete_resp.json()["deleted"] is True

    monkeypatch.delenv("MULTI_KB_ENABLED", raising=False)
    reset_settings()
    reset_container()


@pytest.mark.asyncio
async def test_kb_api_disabled_by_default(client: AsyncClient) -> None:
    resp = await client.get("/api/knowledge-bases")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_features_endpoint_includes_multi_kb(client: AsyncClient) -> None:
    resp = await client.get("/api/config/features")
    assert resp.status_code == 200
    body = resp.json()
    assert "multi_kb_enabled" in body
    assert body["multi_kb_enabled"] is False
