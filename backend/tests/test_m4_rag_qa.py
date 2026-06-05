"""M4 RAG QA orchestrator tests (offline fakes)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest

from app.config import reset_settings
from app.dependencies import create_dependencies, reset_container
from app.interfaces import IDocumentRepository, ILLMClient, ISessionRepository
from app.orchestrators.conversation import ConversationManager, create_conversation_manager
from app.orchestrators.rag_qa import (
    RagQaOrchestrator,
    build_citations,
    build_context_block,
    build_rag_messages,
    create_rag_qa_orchestrator,
    format_position_label,
    format_source_label,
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
from app.services.retrieval import RetrievalService
from tests.fakes import FakeLLM


class _FakeEmbedder:
    def __init__(self) -> None:
        self.last_query: str | None = None

    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        self.last_query = text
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
    """In-memory ISessionRepository for offline RAG tests."""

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
    """In-memory IDocumentRepository for citation mapping tests."""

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

    def list_chunks_for_document(
        self,
        document_id: str,
        *,
        limit: int | None = None,
    ) -> list[ChunkRecord]:
        chunks = [c for c in self._chunks.values() if c.document_id == document_id]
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
        pass

    def delete_document(self, document_id: str) -> None:
        self._documents.pop(document_id, None)


def _scored_chunk(
    chunk_id: str,
    *,
    filename: str | None = "手册.pdf",
    content: str = "片段正文",
    position_meta: dict[str, Any] | None = None,
) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        document_id="doc-1",
        content=content,
        score=0.9,
        filename=filename,
        position_meta=position_meta or {"page": 3},
    )


@pytest.fixture
def session_repo() -> _MemorySessionRepository:
    return _MemorySessionRepository()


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
            chunk_count=1,
        )
    )
    repo.add_chunks(
        "doc-1",
        [
            ChunkRecord(
                id="chunk-1",
                document_id="doc-1",
                chunk_index=0,
                content="库内分块文本",
                position_meta={"page": 3},
            ),
        ],
    )
    return repo


@pytest.fixture
def conversation(session_repo: _MemorySessionRepository) -> ConversationManager:
    return create_conversation_manager(
        session_repo,
        max_context_turns=2,
        max_context_tokens=8000,
    )


@pytest.fixture
def retrieval() -> RetrievalService:
    chunks = [_scored_chunk("chunk-1")]
    return RetrievalService(_FakeEmbedder(), _FakeVectorStore(chunks), default_top_k=3)


@pytest.fixture
def orchestrator(
    conversation: ConversationManager,
    retrieval: RetrievalService,
    document_repo: _MemoryDocumentRepository,
    fake_llm: FakeLLM,
) -> RagQaOrchestrator:
    return create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=fake_llm,
        document_repo=document_repo,
        top_k=2,
    )


async def _collect_events(stream: AsyncIterator[QAEvent]) -> list[QAEvent]:
    return [event async for event in stream]


def test_format_position_and_source_labels() -> None:
    assert format_position_label({"page": 3}) == "第3页"
    assert format_position_label({"slide": 2}) == "幻灯片2"
    assert format_position_label({"sheet": "S1", "row_start": 5, "row_end": 8}) == "S1 行5-8"
    assert format_position_label({"paragraph": 0}) == "段落0"
    assert format_position_label({"char_start": 1, "char_end": 9}) == "字符1-9"
    assert format_position_label({}) == ""
    assert format_position_label({"sheet": "OnlySheet"}) == "OnlySheet"
    assert format_source_label("文件A.pdf", {"page": 3}) == "文件A.pdf 第3页"
    assert format_source_label("readme.md", {}) == "readme.md"


def test_build_context_block_numbering() -> None:
    block = build_context_block([_scored_chunk("c1"), _scored_chunk("c2", content="第二段")])
    assert "[1]" in block
    assert "[2]" in block
    assert "手册.pdf" in block
    assert build_context_block([]).startswith("参考片段：（无检索结果）")


def test_build_rag_messages_includes_system_history_and_context() -> None:
    history = [
        MessageRecord(
            id="1",
            session_id="s",
            role="user",
            content="上一轮问题",
        ),
        MessageRecord(
            id="2",
            session_id="s",
            role="assistant",
            content="上一轮回答",
        ),
    ]
    messages = build_rag_messages(history, [_scored_chunk("c1")], "现在问什么？")
    assert messages[0].role == "system"
    assert messages[1].content == "上一轮问题"
    assert messages[2].content == "上一轮回答"
    assert "参考片段" in messages[-1].content
    assert "现在问什么？" in messages[-1].content


def test_build_citations_uses_repository_chunk() -> None:
    chunks = [_scored_chunk("chunk-1", filename=None)]
    citations = build_citations(chunks, _MemoryDocumentRepository())
    assert len(citations) == 1
    assert citations[0].filename == "doc-1"


def test_build_citations_from_memory_repo(document_repo: _MemoryDocumentRepository) -> None:
    citations = build_citations([_scored_chunk("chunk-1")], document_repo)
    assert citations[0].filename == "手册.pdf"
    assert citations[0].snippet == "库内分块文本"
    assert citations[0].position_meta == {"page": 3}


@pytest.mark.asyncio
async def test_answer_stream_event_sequence_and_persistence(
    orchestrator: RagQaOrchestrator,
    conversation: ConversationManager,
    session_repo: _MemorySessionRepository,
) -> None:
    session_id = conversation.create_session("rag-test")
    conversation.append_message(session_id, "user", "历史问题")
    conversation.append_message(session_id, "assistant", "历史回答")

    events = await _collect_events(
        orchestrator.answer_stream(session_id, "  什么是 RAG？  "),
    )

    assert [e.event for e in events] == ["token", "token", "citations", "done"]
    assert events[0].delta == "答"
    assert events[1].delta == "案"
    assert events[2].citations is not None
    assert len(events[2].citations) == 1
    assert isinstance(events[2].citations[0], Citation)
    assert events[3].message_id is not None

    messages = session_repo.get_messages(session_id)
    assert len(messages) == 4
    assert messages[-2].role == "user"
    assert messages[-2].content == "什么是 RAG？"
    assert messages[-1].role == "assistant"
    assert messages[-1].content == "答案"
    assert messages[-1].citations is not None
    assert messages[-1].citations[0]["filename"] == "手册.pdf"


@pytest.mark.asyncio
async def test_answer_stream_renames_placeholder_session_on_first_turn(
    orchestrator: RagQaOrchestrator,
    conversation: ConversationManager,
    session_repo: _MemorySessionRepository,
) -> None:
    session_id = conversation.create_session("新会话")
    events = await _collect_events(
        orchestrator.answer_stream(session_id, "什么是层次分析法 AHP？"),
    )
    done = events[-1]
    assert done.event == "done"
    assert done.session_title == "层次分析法简介"
    assert session_repo.list_sessions()[0].title == "层次分析法简介"


@pytest.mark.asyncio
async def test_answer_stream_skips_rename_when_title_custom(
    orchestrator: RagQaOrchestrator,
    conversation: ConversationManager,
    session_repo: _MemorySessionRepository,
) -> None:
    session_id = conversation.create_session("我的调研笔记")
    conversation.update_session_title(session_id, "我的调研笔记", manual=True)
    await _collect_events(orchestrator.answer_stream(session_id, "你好"))
    assert session_repo.list_sessions()[0].title == "我的调研笔记"


@pytest.mark.asyncio
async def test_answer_stream_uses_trimmed_history(
    orchestrator: RagQaOrchestrator,
    conversation: ConversationManager,
) -> None:
    session_id = conversation.create_session("trim")
    for i in range(4):
        conversation.append_message(session_id, "user", f"u{i}")
        conversation.append_message(session_id, "assistant", f"a{i}")

    llm = FakeLLM(tokens=["ok"])
    orchestrator._llm = llm  # noqa: SLF001
    await _collect_events(orchestrator.answer_stream(session_id, "新问题"))

    assert llm.last_messages is not None
    contents = [m.content for m in llm.last_messages if m.role == "user"]
    assert "u0" not in contents
    assert "新问题" in contents[-1]


@pytest.mark.asyncio
async def test_answer_stream_empty_question_yields_error(
    orchestrator: RagQaOrchestrator,
    conversation: ConversationManager,
) -> None:
    session_id = conversation.create_session("empty")
    events = await _collect_events(orchestrator.answer_stream(session_id, "   "))
    assert len(events) == 1
    assert events[0].event == "error"
    assert events[0].code == "validation_error"
    assert len(conversation.get_history(session_id)) == 0


@pytest.mark.asyncio
async def test_answer_stream_llm_error_no_persistence(
    orchestrator: RagQaOrchestrator,
    conversation: ConversationManager,
) -> None:
    session_id = conversation.create_session("err")
    orchestrator._llm = FakeLLM(fail=True)  # noqa: SLF001
    events = await _collect_events(orchestrator.answer_stream(session_id, "问"))
    assert events[-1].event == "error"
    assert events[-1].code == "llm_error"
    assert len(conversation.get_history(session_id)) == 0


@pytest.mark.asyncio
async def test_retrieval_called_with_question(
    orchestrator: RagQaOrchestrator,
    conversation: ConversationManager,
    retrieval: RetrievalService,
) -> None:
    session_id = conversation.create_session("retrieve")
    embedder = retrieval._embedder  # noqa: SLF001
    assert isinstance(embedder, _FakeEmbedder)
    await _collect_events(orchestrator.answer_stream(session_id, "检索关键词"))
    assert embedder.last_query == "检索关键词"


def test_create_rag_qa_orchestrator_factory(
    conversation: ConversationManager,
    retrieval: RetrievalService,
    document_repo: _MemoryDocumentRepository,
) -> None:
    orch = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=FakeLLM(),
        document_repo=document_repo,
    )
    assert isinstance(orch, RagQaOrchestrator)


def test_di_wires_rag_qa_orchestrator() -> None:
    reset_container()
    reset_settings()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.rag_qa is not None
    assert isinstance(deps.rag_qa, RagQaOrchestrator)
    reset_container()
    monkeypatch.undo()


def test_memory_repos_satisfy_protocols(
    session_repo: _MemorySessionRepository,
    document_repo: _MemoryDocumentRepository,
) -> None:
    assert isinstance(session_repo, ISessionRepository)
    assert isinstance(document_repo, IDocumentRepository)


def test_fake_llm_satisfies_protocol(fake_llm: FakeLLM) -> None:
    assert isinstance(fake_llm, ILLMClient)
