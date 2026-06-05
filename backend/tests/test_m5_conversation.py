"""M5 conversation manager tests (in-memory fake repository)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from app.config import reset_settings
from app.dependencies import create_dependencies, reset_container
from app.interfaces import ISessionRepository
from app.orchestrators.conversation import (
    ConversationManager,
    IContextSummarizer,
    create_conversation_manager,
    estimate_tokens,
    trim_messages,
)
from app.schemas.types import MessageRecord, SessionMeta


class _MemorySessionRepository:
    """In-memory ISessionRepository for offline tests."""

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
        items = [s for s in self._sessions.values() if s.archived == archived]
        return sorted(
            items,
            key=lambda s: s.updated_at or datetime.min.replace(tzinfo=UTC),
            reverse=True,
        )

    def get_session(self, session_id: str) -> SessionMeta | None:
        return self._sessions.get(session_id)

    def add_message(self, session_id: str, msg: MessageRecord) -> str:
        if session_id not in self._sessions:
            raise KeyError(f"session missing: {session_id}")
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


def _msg(
    session_id: str,
    role: str,
    content: str,
    *,
    msg_id: str | None = None,
) -> MessageRecord:
    return MessageRecord(
        id=msg_id or str(uuid.uuid4()),
        session_id=session_id,
        role=role,  # type: ignore[arg-type]
        content=content,
    )


@pytest.fixture
def repo() -> _MemorySessionRepository:
    return _MemorySessionRepository()


@pytest.fixture
def manager(repo: _MemorySessionRepository) -> ConversationManager:
    return ConversationManager(repo, max_context_turns=2, max_context_tokens=50)


def test_estimate_tokens() -> None:
    assert estimate_tokens("") == 1
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 40) == 10


def test_create_and_list_sessions(manager: ConversationManager) -> None:
    s1 = manager.create_session("first")
    s2 = manager.create_session(None)
    sessions = manager.list_sessions()
    assert len(sessions) == 2
    titles = {s.title for s in sessions}
    assert "first" in titles
    assert None in titles
    assert s1 != s2


def test_append_and_get_history(manager: ConversationManager) -> None:
    sid = manager.create_session("chat")
    manager.append_message(sid, "user", "hello")
    manager.append_message(sid, "assistant", "hi there")
    history = manager.get_history(sid)
    assert len(history) == 2
    assert history[0].role == "user"
    assert history[0].content == "hello"
    assert history[1].role == "assistant"
    assert history[1].content == "hi there"


def test_trim_keeps_last_n_turns() -> None:
    sid = "s1"
    messages = [
        _msg(sid, "user", "u1"),
        _msg(sid, "assistant", "a1"),
        _msg(sid, "user", "u2"),
        _msg(sid, "assistant", "a2"),
        _msg(sid, "user", "u3"),
        _msg(sid, "assistant", "a3"),
    ]
    trimmed = trim_messages(messages, max_turns=2, max_tokens=10_000)
    assert [m.content for m in trimmed] == ["u2", "a2", "u3", "a3"]


def test_trim_drops_oldest_when_over_token_budget() -> None:
    sid = "s1"
    long = "x" * 200
    messages = [
        _msg(sid, "user", long),
        _msg(sid, "assistant", "short"),
        _msg(sid, "user", "u2"),
        _msg(sid, "assistant", "a2"),
    ]
    trimmed = trim_messages(messages, max_turns=10, max_tokens=30)
    assert trimmed
    assert trimmed[0].content != long or len(trimmed) < len(messages)


def test_get_trimmed_context_integration(manager: ConversationManager) -> None:
    sid = manager.create_session("t")
    for i in range(3):
        manager.append_message(sid, "user", f"question-{i}")
        manager.append_message(sid, "assistant", f"answer-{i}")
    ctx = manager.get_trimmed_context(sid)
    assert len(ctx) <= 4
    assert ctx[-2].content == "question-2"
    assert ctx[-1].content == "answer-2"


def test_summarizer_extension_property() -> None:
    class _FakeSummarizer:
        def summarize(
            self,
            messages: list[MessageRecord],
            *,
            existing_summary: str | None = None,
        ) -> str:
            return "summary"

    mgr = ConversationManager(
        _MemorySessionRepository(),
        summarizer=_FakeSummarizer(),
    )
    assert isinstance(mgr.summarizer, IContextSummarizer)


def test_runtime_checkable_summarizer() -> None:
    class _FakeSummarizer:
        def summarize(
            self,
            messages: list[MessageRecord],
            *,
            existing_summary: str | None = None,
        ) -> str:
            return "x"

    assert isinstance(_FakeSummarizer(), IContextSummarizer)


def test_create_conversation_manager_factory(repo: _MemorySessionRepository) -> None:
    mgr = create_conversation_manager(repo, max_context_turns=5, max_context_tokens=100)
    assert isinstance(mgr, ConversationManager)


def test_di_wires_conversation_manager() -> None:
    reset_container()
    reset_settings()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.conversation is not None
    assert isinstance(deps.conversation, ConversationManager)
    reset_container()
    monkeypatch.undo()


def test_memory_repo_satisfies_protocol(repo: _MemorySessionRepository) -> None:
    assert isinstance(repo, ISessionRepository)
