"""M2 API layer tests (httpx + dependency_overrides, offline)."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator, Generator
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient

from app.api.deps import (
    get_conversation,
    get_document_repo,
    get_ingestion,
    get_rag_qa,
)
from app.api.sse import format_sse_event
from app.exceptions import NotFoundError
from app.main import app
from app.orchestrators.conversation import ConversationManager
from app.schemas.types import (
    Citation,
    DocumentMeta,
    IngestFile,
    IngestResult,
    MessageRecord,
    QAEvent,
    SessionMeta,
)


class _FakeIngestion:
    def __init__(self) -> None:
        self.ingested: list[IngestFile] = []
        self.deleted: list[str] = []

    async def ingest(self, file: IngestFile) -> IngestResult:
        self.ingested.append(file)
        return IngestResult(
            document_id="doc-fake-1",
            chunk_count=3,
            status="indexed",
        )

    def delete_document(self, document_id: str) -> None:
        if document_id == "missing":
            raise NotFoundError(message="文档不存在")
        self.deleted.append(document_id)


class _FakeDocumentRepo:
    def __init__(self) -> None:
        now = datetime.now(UTC)
        self._docs = [
            DocumentMeta(
                id="doc-1",
                filename="a.pdf",
                file_type="pdf",
                file_path="/data/a.pdf",
                file_hash="hash1",
                status="indexed",
                chunk_count=5,
                created_at=now,
                updated_at=now,
            ),
        ]

    def create_document(self, meta: DocumentMeta) -> str:
        self._docs.append(meta)
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[Any]) -> None:
        pass

    def get_chunk(self, chunk_id: str) -> Any:
        return None

    def list_documents(self) -> list[DocumentMeta]:
        return list(self._docs)

    def get_document(self, document_id: str) -> DocumentMeta | None:
        for doc in self._docs:
            if doc.id == document_id:
                return doc
        return None

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        return None

    def update_document(self, meta: DocumentMeta) -> None:
        pass

    def clear_chunks(self, document_id: str) -> None:
        pass

    def delete_document(self, document_id: str) -> None:
        self._docs = [d for d in self._docs if d.id != document_id]


class _FakeSessionRepo:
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


class _FakeRagQa:
    async def answer_stream(
        self,
        session_id: str,
        question: str,
        *,
        document_ids: list[str] | None = None,
        tags: list[str] | None = None,
        kb_ids: list[str] | None = None,
    ) -> AsyncIterator[QAEvent]:
        _ = session_id, document_ids, tags, kb_ids
        if not question.strip():
            yield QAEvent(
                event="error",
                code="validation_error",
                message="问题不能为空",
            )
            return
        yield QAEvent(event="token", delta="你")
        yield QAEvent(event="token", delta="好")
        yield QAEvent(
            event="citations",
            citations=[
                Citation(
                    index=1,
                    document_id="doc-1",
                    filename="a.pdf",
                    position_meta={"page": 1},
                    snippet="片段",
                ),
            ],
        )
        yield QAEvent(event="done", message_id="msg-assistant-1")


def _parse_sse_body(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        event_name = ""
        data: dict[str, Any] = {}
        for line in block.split("\n"):
            if line.startswith("event: "):
                event_name = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
        events.append((event_name, data))
    return events


@pytest.fixture
def api_overrides() -> Generator[
    tuple[_FakeIngestion, _FakeDocumentRepo, ConversationManager, _FakeRagQa],
    None,
    None,
]:
    fake_ingestion = _FakeIngestion()
    fake_repo = _FakeDocumentRepo()
    conversation = ConversationManager(_FakeSessionRepo())
    fake_rag = _FakeRagQa()
    app.dependency_overrides[get_ingestion] = lambda: fake_ingestion
    app.dependency_overrides[get_document_repo] = lambda: fake_repo
    app.dependency_overrides[get_conversation] = lambda: conversation
    app.dependency_overrides[get_rag_qa] = lambda: fake_rag
    yield fake_ingestion, fake_repo, conversation, fake_rag
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_upload_document(
    client: AsyncClient,
    api_overrides: tuple[_FakeIngestion, _FakeDocumentRepo, ConversationManager, _FakeRagQa],
) -> None:
    fake_ingestion, *_ = api_overrides
    response = await client.post(
        "/api/documents",
        files={"file": ("notes.txt", b"hello knowledge", "text/plain")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["document_id"] == "doc-fake-1"
    assert body["filename"] == "notes.txt"
    assert body["chunk_count"] == 3
    assert body["status"] == "indexed"
    assert len(fake_ingestion.ingested) == 1
    assert fake_ingestion.ingested[0].filename == "notes.txt"


@pytest.mark.asyncio
async def test_list_documents(
    client: AsyncClient,
    api_overrides: object,
) -> None:
    response = await client.get("/api/documents")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["document_id"] == "doc-1"
    assert body[0]["filename"] == "a.pdf"
    assert body[0]["status"] == "indexed"
    assert body[0]["chunk_count"] == 5


@pytest.mark.asyncio
async def test_delete_document(
    client: AsyncClient,
    api_overrides: tuple[_FakeIngestion, _FakeDocumentRepo, ConversationManager, _FakeRagQa],
) -> None:
    fake_ingestion, *_ = api_overrides
    response = await client.delete("/api/documents/doc-1")
    assert response.status_code == 200
    assert response.json()["deleted"] is True
    assert fake_ingestion.deleted == ["doc-1"]


@pytest.mark.asyncio
async def test_delete_document_not_found(
    client: AsyncClient,
    api_overrides: object,
) -> None:
    response = await client.delete("/api/documents/missing")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


@pytest.mark.asyncio
async def test_create_and_list_sessions(
    client: AsyncClient,
    api_overrides: object,
) -> None:
    create_resp = await client.post("/api/sessions", json={"title": "测试会话"})
    assert create_resp.status_code == 200
    created = create_resp.json()
    assert "session_id" in created
    assert created["title"] == "测试会话"

    list_resp = await client.get("/api/sessions")
    assert list_resp.status_code == 200
    sessions = list_resp.json()
    assert any(s["session_id"] == created["session_id"] for s in sessions)


@pytest.mark.asyncio
async def test_get_session_messages(
    client: AsyncClient,
    api_overrides: tuple[_FakeIngestion, _FakeDocumentRepo, ConversationManager, _FakeRagQa],
) -> None:
    _, _, conversation, _ = api_overrides
    session_id = conversation.create_session("历史")
    conversation.append_message(session_id, "user", "你好")
    conversation.append_message(
        session_id,
        "assistant",
        "你好！",
        citations=[{"document_id": "doc-1"}],
    )

    response = await client.get(f"/api/sessions/{session_id}/messages")
    assert response.status_code == 200
    messages = response.json()
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["citations"] == [{"document_id": "doc-1"}]


@pytest.mark.asyncio
async def test_get_messages_session_not_found(
    client: AsyncClient,
    api_overrides: object,
) -> None:
    response = await client.get("/api/sessions/nonexistent/messages")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


@pytest.mark.asyncio
async def test_chat_sse_stream(
    client: AsyncClient,
    api_overrides: tuple[_FakeIngestion, _FakeDocumentRepo, ConversationManager, _FakeRagQa],
) -> None:
    _, _, conversation, _ = api_overrides
    session_id = conversation.create_session(None)

    async with client.stream(
        "POST",
        "/api/chat",
        json={"session_id": session_id, "question": "什么是 RAG？"},
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        body = await response.aread()

    events = _parse_sse_body(body.decode())
    assert [name for name, _ in events] == ["token", "token", "citations", "done"]
    assert events[0][1]["delta"] == "你"
    assert events[1][1]["delta"] == "好"
    assert len(events[2][1]["citations"]) == 1
    assert events[2][1]["citations"][0]["filename"] == "a.pdf"
    assert events[3][1]["message_id"] == "msg-assistant-1"


@pytest.mark.asyncio
async def test_chat_validation_error_body(
    client: AsyncClient,
    api_overrides: tuple[_FakeIngestion, _FakeDocumentRepo, ConversationManager, _FakeRagQa],
) -> None:
    _, _, conversation, _ = api_overrides
    session_id = conversation.create_session(None)
    response = await client.post(
        "/api/chat",
        json={"session_id": session_id, "question": ""},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_format_sse_event_shapes() -> None:
    stage_frame = format_sse_event(QAEvent(event="stage", stage="generating"))
    assert "event: stage\n" in stage_frame
    assert '"stage": "generating"' in stage_frame

    token_frame = format_sse_event(QAEvent(event="token", delta="x"))
    assert "event: token\n" in token_frame
    assert '"delta": "x"' in token_frame

    cite_frame = format_sse_event(
        QAEvent(
            event="citations",
            citations=[
                Citation(
                    index=1,
                    document_id="d1",
                    filename="f.txt",
                    snippet="s",
                ),
            ],
        ),
    )
    assert "event: citations\n" in cite_frame
    assert '"document_id": "d1"' in cite_frame
