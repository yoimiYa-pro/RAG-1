"""IM33: Knowledge graph from chunks (rule-based, default OFF)."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import reset_settings
from app.dependencies import reset_container
from app.main import app
from app.repositories.database import init_database
from app.repositories.document_repo import SqlDocumentRepository
from app.schemas.types import ChunkRecord, DocumentMeta
from app.services.knowledge_graph import (
    build_knowledge_graph,
    extract_entities_from_text,
    filter_documents_for_graph,
)


class _KgMemoryDocumentRepository:
    """In-memory repo with chunks for knowledge graph API tests."""

    def __init__(self) -> None:
        self._documents: dict[str, DocumentMeta] = {}
        self._chunks: dict[str, list[ChunkRecord]] = {}

    def create_document(self, meta: DocumentMeta) -> str:
        self._documents[meta.id] = meta
        self._chunks.setdefault(meta.id, [])
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        self._chunks.setdefault(document_id, []).extend(chunks)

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
        return list(self._documents.values())

    def get_document(self, document_id: str) -> DocumentMeta | None:
        return self._documents.get(document_id)

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        return None

    def update_document(self, meta: DocumentMeta) -> None:
        self._documents[meta.id] = meta

    def clear_chunks(self, document_id: str) -> None:
        self._chunks[document_id] = []

    def delete_document(self, document_id: str) -> None:
        self._documents.pop(document_id, None)
        self._chunks.pop(document_id, None)


def _indexed_doc(doc_id: str, filename: str, *, kb_id: str = "default") -> DocumentMeta:
    now = datetime.now(UTC)
    return DocumentMeta(
        id=doc_id,
        filename=filename,
        file_type="txt",
        file_path=f"/fake/{filename}",
        file_hash=f"hash-{doc_id}",
        status="indexed",
        chunk_count=1,
        kb_id=kb_id,
        created_at=now,
        updated_at=now,
    )


def test_extract_entities_finds_chinese_and_english() -> None:
    text = "RAG 系统使用 Elasticsearch 做检索增强生成。"
    labels = extract_entities_from_text(text)
    assert "RAG" in labels
    assert "Elasticsearch" in labels
    assert any("检索" in label or "增强" in label for label in labels)


def test_build_knowledge_graph_cooccurrence_network() -> None:
    doc = _indexed_doc("d1", "手册.pdf")
    chunks = [
        ChunkRecord(
            id="c1",
            document_id="d1",
            chunk_index=0,
            content="RAG 与 Elasticsearch 用于检索增强。",
        ),
        ChunkRecord(
            id="c2",
            document_id="d1",
            chunk_index=1,
            content="RAG 与 Elasticsearch 做向量检索。",
        ),
    ]
    graph = build_knowledge_graph(
        [doc],
        {"d1": chunks},
        min_entity_freq=2,
        min_cooccur_weight=2,
        top_entities=50,
        edge_kinds=["co_occurs"],
        include_documents=False,
    )
    entity_nodes = [n for n in graph.nodes if n.kind == "entity"]
    assert entity_nodes
    assert all(n.frequency >= 2 for n in entity_nodes)
    co = [e for e in graph.edges if e.kind == "co_occurs"]
    assert co
    assert all(e.weight >= 2 for e in co)
    assert graph.document_count == 0


def test_build_knowledge_graph_filters_low_frequency_entities() -> None:
    doc = _indexed_doc("d1", "手册.pdf")
    chunks = [
        ChunkRecord(
            id="c1",
            document_id="d1",
            chunk_index=0,
            content="RAG 与 Elasticsearch 用于检索增强。",
        ),
    ]
    graph = build_knowledge_graph(
        [doc],
        {"d1": chunks},
        min_entity_freq=2,
        include_documents=False,
    )
    assert graph.nodes == []
    assert graph.edges == []


def test_build_knowledge_graph_include_documents_and_contains() -> None:
    doc = _indexed_doc("d1", "手册.pdf")
    chunks = [
        ChunkRecord(
            id="c1",
            document_id="d1",
            chunk_index=0,
            content="RAG 与 Elasticsearch 用于检索增强。",
        ),
        ChunkRecord(
            id="c2",
            document_id="d1",
            chunk_index=1,
            content="RAG 与 Elasticsearch 做向量检索。",
        ),
    ]
    graph = build_knowledge_graph(
        [doc],
        {"d1": chunks},
        min_entity_freq=2,
        min_cooccur_weight=2,
        edge_kinds=["contains", "co_occurs"],
        include_documents=True,
    )
    kinds = {n.kind for n in graph.nodes}
    assert "document" in kinds
    assert "entity" in kinds
    assert graph.document_count == 1
    contains = [e for e in graph.edges if e.kind == "contains"]
    assert contains


def test_build_knowledge_graph_top_entities_truncation() -> None:
    doc = _indexed_doc("d1", "手册.pdf")
    chunks = [
        ChunkRecord(
            id=f"c{i}",
            document_id="d1",
            chunk_index=i,
            content=f"RAG 与 Elasticsearch 用于检索增强 topic{i % 3}。",
        )
        for i in range(6)
    ]
    graph = build_knowledge_graph(
        [doc],
        {"d1": chunks},
        min_entity_freq=2,
        min_cooccur_weight=2,
        top_entities=2,
        include_documents=False,
    )
    entity_nodes = [n for n in graph.nodes if n.kind == "entity"]
    assert len(entity_nodes) <= 2
    assert graph.truncated is True


def test_filter_documents_for_graph_scope() -> None:
    docs = [
        _indexed_doc("a", "a.txt", kb_id="kb1"),
        _indexed_doc("b", "b.txt", kb_id="kb2"),
    ]
    filtered = filter_documents_for_graph(docs, document_ids=["a"], kb_ids=None)
    assert [d.id for d in filtered] == ["a"]
    filtered_kb = filter_documents_for_graph(docs, document_ids=None, kb_ids=["kb2"])
    assert [d.id for d in filtered_kb] == ["b"]


@pytest.fixture
def kg_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[AsyncClient, _KgMemoryDocumentRepository], None, None]:
    from app.api.deps import get_document_repo

    monkeypatch.setenv("KNOWLEDGE_GRAPH_ENABLED", "true")
    reset_settings()
    reset_container()
    repo = _KgMemoryDocumentRepository()
    doc = _indexed_doc("doc-kg", "图谱.txt")
    repo.create_document(doc)
    repo.add_chunks(
        "doc-kg",
        [
            ChunkRecord(
                id="chunk-1",
                document_id="doc-kg",
                chunk_index=0,
                content="知识图谱展示 RAG 与向量数据库 Neo4j 共现关系。",
            ),
            ChunkRecord(
                id="chunk-2",
                document_id="doc-kg",
                chunk_index=1,
                content="RAG 与 Neo4j 支持知识图谱与向量检索。",
            ),
        ],
    )
    app.dependency_overrides[get_document_repo] = lambda: repo
    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")
    yield client, repo
    app.dependency_overrides.clear()
    reset_settings()
    reset_container()


@pytest.mark.asyncio
async def test_knowledge_graph_disabled_returns_404(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KNOWLEDGE_GRAPH_ENABLED", "false")
    reset_settings()
    response = await client.get("/api/knowledge-graph")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_knowledge_graph_returns_cooccurrence_nodes_and_edges(
    kg_client: tuple[AsyncClient, _KgMemoryDocumentRepository],
) -> None:
    client, _repo = kg_client
    response = await client.get(
        "/api/knowledge-graph",
        params={"edge_kinds": ["co_occurs"], "include_documents": False},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["chunk_count"] >= 2
    assert len(body["nodes"]) >= 2
    assert len(body["edges"]) >= 1
    node_kinds = {n["kind"] for n in body["nodes"]}
    assert node_kinds == {"entity"}
    assert all(n["frequency"] >= 2 for n in body["nodes"])


@pytest.mark.asyncio
async def test_knowledge_graph_query_params(
    kg_client: tuple[AsyncClient, _KgMemoryDocumentRepository],
) -> None:
    client, _repo = kg_client
    response = await client.get(
        "/api/knowledge-graph",
        params={
            "top_entities": 5,
            "min_cooccur_weight": 2,
            "min_entity_freq": 2,
            "edge_kinds": ["co_occurs"],
            "include_documents": True,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["document_count"] >= 1
    assert len(body["nodes"]) <= 6


@pytest.mark.asyncio
async def test_feature_flags_default_knowledge_graph_off(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KNOWLEDGE_GRAPH_ENABLED", "false")
    reset_settings()
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    assert response.json()["knowledge_graph_enabled"] is False


@pytest.mark.asyncio
async def test_feature_flags_knowledge_graph_when_enabled(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KNOWLEDGE_GRAPH_ENABLED", "true")
    reset_settings()
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    assert response.json()["knowledge_graph_enabled"] is True


def test_sql_list_chunks_for_document(tmp_path) -> None:
    from pathlib import Path

    db_path = Path(tmp_path) / "im33.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    init_database(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    repo = SqlDocumentRepository(factory)
    doc = _indexed_doc("sql-doc", "sql.txt")
    repo.create_document(doc)
    repo.add_chunks(
        "sql-doc",
        [
            ChunkRecord(
                id="sc1",
                document_id="sql-doc",
                chunk_index=0,
                content="chunk zero",
            ),
            ChunkRecord(
                id="sc2",
                document_id="sql-doc",
                chunk_index=1,
                content="chunk one",
            ),
        ],
    )
    listed = repo.list_chunks_for_document("sql-doc", limit=1)
    assert len(listed) == 1
    assert listed[0].chunk_index == 0
