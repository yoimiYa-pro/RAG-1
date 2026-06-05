"""Session rename, archive, and delete API."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Generator
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_conversation
from app.main import app
from app.orchestrators.conversation import ConversationManager
from app.schemas.types import MessageRecord, SessionMeta


class _FakeSessionRepo:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionMeta] = {}
        self._messages: dict[str, list[MessageRecord]] = {}

    def create_session(self, title: str | None) -> str:
        sid = str(uuid.uuid4())
        now = datetime.now(UTC)
        self._sessions[sid] = SessionMeta(
            id=sid,
            title=title,
            archived=False,
            title_manual=False,
            created_at=now,
            updated_at=now,
        )
        self._messages[sid] = []
        return sid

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
        s = self._sessions[session_id]
        self._sessions[session_id] = SessionMeta(
            id=s.id,
            title=title,
            archived=s.archived,
            title_manual=manual,
            created_at=s.created_at,
            updated_at=datetime.now(UTC),
        )

    def set_session_archived(self, session_id: str, *, archived: bool) -> None:
        s = self._sessions[session_id]
        self._sessions[session_id] = SessionMeta(
            id=s.id,
            title=s.title,
            archived=archived,
            title_manual=s.title_manual,
            created_at=s.created_at,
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


@pytest.fixture
def conversation_override() -> Generator[ConversationManager, None, None]:
    manager = ConversationManager(_FakeSessionRepo())
    app.dependency_overrides[get_conversation] = lambda: manager
    yield manager
    app.dependency_overrides.clear()


@pytest.fixture
async def client(
    conversation_override: ConversationManager,
) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_patch_rename_sets_manual(
    client: AsyncClient,
    conversation_override: ConversationManager,
) -> None:
    sid = conversation_override.create_session("新会话")
    res = await client.patch(f"/api/sessions/{sid}", json={"title": "我的笔记"})
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == "我的笔记"
    assert data["title_manual"] is True


@pytest.mark.asyncio
async def test_archive_and_list(
    client: AsyncClient,
    conversation_override: ConversationManager,
) -> None:
    sid = conversation_override.create_session("待归档")
    res = await client.post(f"/api/sessions/{sid}/archive", json={"archived": True})
    assert res.status_code == 200
    active = await client.get("/api/sessions", params={"archived": False})
    archived = await client.get("/api/sessions", params={"archived": True})
    assert active.json() == []
    assert len(archived.json()) == 1


@pytest.mark.asyncio
async def test_delete_session(
    client: AsyncClient,
    conversation_override: ConversationManager,
) -> None:
    sid = conversation_override.create_session("删除我")
    res = await client.delete(f"/api/sessions/{sid}")
    assert res.status_code == 200
    assert res.json()["deleted"] is True
    assert conversation_override.get_session(sid) is None
