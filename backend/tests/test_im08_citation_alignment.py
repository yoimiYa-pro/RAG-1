"""IM08 citation alignment tests (offline fakes)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest

from app.config import Settings, reset_settings
from app.dependencies import create_dependencies, reset_container
from app.orchestrators.conversation import ConversationManager, create_conversation_manager
from app.orchestrators.rag_qa import (
    RagQaOrchestrator,
    build_citations,
    build_rag_messages,
    build_system_prompt,
    create_rag_qa_orchestrator,
)
from app.schemas.types import (
    ChunkRecord,
    Citation,
    DocumentMeta,
    MessageRecord,
    QAEvent,
    ScoredChunk,
    SessionMeta,
    VectorPoint,
)
from app.services.citation_alignment import (
    RegexCitationAligner,
    create_citation_aligner,
    extract_cited_indices,
)
from app.services.retrieval import RetrievalService
from tests.fakes import FakeLLM


class _FakeEmbedder:
    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


class _FakeVectorStore:
    def __init__(self, chunks: list[ScoredChunk]) -> None:
        self._chunks = chunks

    def upsert(self, points: list[VectorPoint]) -> None:
        pass

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        return self._chunks[:top_k]

    def delete_by_document(self, document_id: str) -> None:
        pass


class _MemorySessionRepository:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionMeta] = {}
        self._messages: dict[str, list[MessageRecord]] = {}

    def create_session(self, title: str | None) -> str:
        session_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        self._sessions[session_id] = SessionMeta(
            id=session_id,
            title=title,
            archived=False,
            title_manual=False,
            created_at=now,
            updated_at=now,
        )
        self._messages[session_id] = []
        return session_id

    def list_sessions(self, *, archived: bool = False) -> list[SessionMeta]:
        return [s for s in self._sessions.values() if s.archived == archived]

    def get_session(self, session_id: str) -> SessionMeta | None:
        return self._sessions.get(session_id)

    def add_message(self, session_id: str, msg: MessageRecord) -> str:
        self._messages.setdefault(session_id, []).append(msg)
        return msg.id

    def get_messages(self, session_id: str) -> list[MessageRecord]:
        return list(self._messages.get(session_id, []))

    def update_session_title(
        self,
        session_id: str,
        title: str,
        *,
        manual: bool = False,
    ) -> None:
        meta = self._sessions[session_id]
        self._sessions[session_id] = SessionMeta(
            id=meta.id,
            title=title,
            archived=meta.archived,
            title_manual=meta.title_manual or manual,
            created_at=meta.created_at,
            updated_at=datetime.now(UTC),
        )

    def set_session_archived(self, session_id: str, *, archived: bool) -> None:
        meta = self._sessions[session_id]
        self._sessions[session_id] = SessionMeta(
            id=meta.id,
            title=meta.title,
            archived=archived,
            title_manual=meta.title_manual,
            created_at=meta.created_at,
            updated_at=datetime.now(UTC),
        )

    def delete_session(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
        self._messages.pop(session_id, None)

    def update_session_summary(self, session_id: str, summary: str) -> None:
        meta = self._sessions[session_id]
        self._sessions[session_id] = SessionMeta(
            id=meta.id,
            title=meta.title,
            archived=meta.archived,
            title_manual=meta.title_manual,
            summary=summary,
            created_at=meta.created_at,
            updated_at=datetime.now(UTC),
        )


class _MemoryDocumentRepository:
    def __init__(self) -> None:
        self._documents: dict[str, DocumentMeta] = {}
        self._chunks: dict[str, ChunkRecord] = {}

    def create_document(self, meta: DocumentMeta) -> str:
        self._documents[meta.id] = meta
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        for chunk in chunks:
            self._chunks[chunk.id] = chunk

    def get_chunk(self, chunk_id: str) -> ChunkRecord | None:
        return self._chunks.get(chunk_id)

    def list_documents(self) -> list[DocumentMeta]:
        return list(self._documents.values())

    def get_document(self, document_id: str) -> DocumentMeta | None:
        return self._documents.get(document_id)

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        return None

    def update_document(self, meta: DocumentMeta) -> None:
        self._documents[meta.id] = meta

    def clear_chunks(self, document_id: str) -> None:
        pass

    def delete_document(self, document_id: str) -> None:
        self._documents.pop(document_id, None)


def _scored_chunk(chunk_id: str, *, content: str = "片段A") -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        document_id="doc-1",
        content=content,
        score=0.9,
        filename="手册.pdf",
        position_meta={"page": 1},
    )


@pytest.fixture
def document_repo() -> _MemoryDocumentRepository:
    repo = _MemoryDocumentRepository()
    repo.create_document(
        DocumentMeta(
            id="doc-1",
            filename="手册.pdf",
            file_type="pdf",
            file_path="/fake/手册.pdf",
            file_hash="abc",
            status="indexed",
            chunk_count=3,
        )
    )
    for i in range(1, 4):
        repo.add_chunks(
            "doc-1",
            [
                ChunkRecord(
                    id=f"chunk-{i}",
                    document_id="doc-1",
                    chunk_index=i - 1,
                    content=f"库内分块{i}",
                    position_meta={"page": i},
                ),
            ],
        )
    return repo


@pytest.fixture
def conversation() -> ConversationManager:
    return create_conversation_manager(_MemorySessionRepository())


@pytest.fixture
def retrieval_three_chunks() -> RetrievalService:
    chunks = [_scored_chunk(f"chunk-{i}", content=f"片段{i}") for i in range(1, 4)]
    return RetrievalService(_FakeEmbedder(), _FakeVectorStore(chunks), default_top_k=3)


async def _collect_events(stream: AsyncIterator[QAEvent]) -> list[QAEvent]:
    return [event async for event in stream]


@pytest.mark.parametrize(
    ("answer", "max_index", "expected"),
    [
        ("依据[1]与[3]说明。", 3, [1, 3]),
        ("重复[1]再[1][2]", 2, [1, 2]),
        ("越界[0][4][2]", 3, [2]),
        ("无编号纯文本", 5, []),
        ("", 3, []),
    ],
)
def test_extract_cited_indices(answer: str, max_index: int, expected: list[int]) -> None:
    assert extract_cited_indices(answer, max_index) == expected


def test_build_system_prompt_alignment_off_by_default() -> None:
    assert "标注来源编号" not in build_system_prompt()


def test_build_system_prompt_alignment_on() -> None:
    assert "标注来源编号" in build_system_prompt(citation_alignment_enabled=True)


def test_build_rag_messages_includes_alignment_instruction_when_enabled() -> None:
    messages = build_rag_messages(
        [],
        [_scored_chunk("chunk-1")],
        "问题？",
        citation_alignment_enabled=True,
    )
    assert "标注来源编号" in messages[0].content


def test_build_citations_assigns_index() -> None:
    repo = _MemoryDocumentRepository()
    repo.create_document(
        DocumentMeta(
            id="doc-1",
            filename="a.pdf",
            file_type="pdf",
            file_path="/a.pdf",
            file_hash="h",
            status="indexed",
            chunk_count=2,
        )
    )
    chunks = [_scored_chunk("c1"), _scored_chunk("c2", content="b")]
    citations = build_citations(chunks, repo)
    assert [c.index for c in citations] == [1, 2]


def test_mark_citations_and_sse_filter() -> None:
    aligner = RegexCitationAligner()
    base = [
        Citation(index=1, document_id="d", filename="a.pdf", snippet="1"),
        Citation(index=2, document_id="d", filename="a.pdf", snippet="2"),
        Citation(index=3, document_id="d", filename="a.pdf", snippet="3"),
    ]
    marked = aligner.mark_citations(base, [1, 3])
    assert [c.cited for c in marked] == [True, False, True]
    sse = aligner.sse_citations(marked, [1, 3])
    assert [c.index for c in sse] == [1, 3]
    fallback = aligner.sse_citations(marked, [])
    assert len(fallback) == 3


@pytest.mark.asyncio
async def test_answer_stream_alignment_marks_and_filters_sse(
    conversation: ConversationManager,
    retrieval_three_chunks: RetrievalService,
    document_repo: _MemoryDocumentRepository,
) -> None:
    llm = FakeLLM(tokens=["结论", "[1]", "[3]"])
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval_three_chunks,
        llm_client=llm,
        document_repo=document_repo,
        citation_alignment_enabled=True,
        citation_aligner=create_citation_aligner(),
    )
    session_id = conversation.create_session("align")
    events = await _collect_events(orchestrator.answer_stream(session_id, "测试"))

    cite_event = next(e for e in events if e.event == "citations")
    assert cite_event.cited_indices == [1, 3]
    assert cite_event.citations is not None
    assert [c.index for c in cite_event.citations] == [1, 3]
    assert all(c.cited for c in cite_event.citations)

    persisted = conversation.get_history(session_id)[-1]
    assert persisted.citations is not None
    assert len(persisted.citations) == 3
    cited_flags = [item["cited"] for item in persisted.citations]
    assert cited_flags == [True, False, True]


@pytest.mark.asyncio
async def test_answer_stream_alignment_no_markers_fallback(
    conversation: ConversationManager,
    retrieval_three_chunks: RetrievalService,
    document_repo: _MemoryDocumentRepository,
) -> None:
    llm = FakeLLM(tokens=["无编号答案"])
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval_three_chunks,
        llm_client=llm,
        document_repo=document_repo,
        citation_alignment_enabled=True,
    )
    session_id = conversation.create_session("fallback")
    events = await _collect_events(orchestrator.answer_stream(session_id, "测试"))

    cite_event = next(e for e in events if e.event == "citations")
    assert cite_event.cited_indices == []
    assert cite_event.citations is not None
    assert len(cite_event.citations) == 3
    assert all(c.cited for c in cite_event.citations)


@pytest.mark.asyncio
async def test_answer_stream_alignment_disabled_legacy_behavior(
    conversation: ConversationManager,
    retrieval_three_chunks: RetrievalService,
    document_repo: _MemoryDocumentRepository,
) -> None:
    llm = FakeLLM(tokens=["答", "案"])
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval_three_chunks,
        llm_client=llm,
        document_repo=document_repo,
        citation_alignment_enabled=False,
    )
    session_id = conversation.create_session("legacy")
    events = await _collect_events(orchestrator.answer_stream(session_id, "测试"))

    cite_event = next(e for e in events if e.event == "citations")
    assert cite_event.cited_indices is None
    assert cite_event.citations is not None
    assert len(cite_event.citations) == 3


def test_settings_citation_alignment_default() -> None:
    assert Settings(_env_file=()).citation_alignment_enabled is False


def test_di_wires_citation_alignment_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_container()
    reset_settings()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    monkeypatch.setenv("CITATION_ALIGNMENT_ENABLED", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.rag_qa is not None
    assert isinstance(deps.rag_qa, RagQaOrchestrator)
    assert deps.rag_qa._citation_alignment_enabled is True  # noqa: SLF001
    reset_container()
    reset_settings()
