"""IM14: context summary compression for long conversations (offline)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import reset_settings
from app.dependencies import create_dependencies, reset_container
from app.interfaces import ISessionRepository
from app.orchestrators.conversation import (
    SUMMARY_MESSAGE_PREFIX,
    ConversationManager,
    IContextSummarizer,
    compress_with_summary,
    create_conversation_manager,
    needs_trimming,
    split_into_turns,
)
from app.repositories.database import init_database
from app.repositories.session_repo import SqlSessionRepository
from app.schemas.types import MessageRecord, SessionMeta
from app.services.context_summarizer import LlmContextSummarizer, create_context_summarizer
from tests.fakes import FakeLLM


class _MemorySessionRepository:
    """In-memory ISessionRepository for IM14 tests."""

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
            summary=meta.summary,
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
            summary=meta.summary,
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


class FakeContextSummarizer:
    """Deterministic summarizer for offline tests."""

    def __init__(self, *, result: str = "压缩摘要") -> None:
        self.result = result
        self.calls: list[tuple[list[MessageRecord], str | None]] = []

    def summarize(
        self,
        messages: list[MessageRecord],
        *,
        existing_summary: str | None = None,
    ) -> str:
        self.calls.append((list(messages), existing_summary))
        joined = "|".join(m.content for m in messages)
        return f"{self.result}:{joined}"


def _seed_turns(
    manager: ConversationManager,
    session_id: str,
    *,
    turn_count: int,
    user_prefix: str = "u",
    assistant_prefix: str = "a",
) -> None:
    for i in range(turn_count):
        manager.append_message(session_id, "user", f"{user_prefix}{i}")
        manager.append_message(session_id, "assistant", f"{assistant_prefix}{i}")


def test_needs_trimming_by_turns() -> None:
    sid = "s"
    messages = [
        MessageRecord(id="1", session_id=sid, role="user", content="u0"),
        MessageRecord(id="2", session_id=sid, role="assistant", content="a0"),
        MessageRecord(id="3", session_id=sid, role="user", content="u1"),
        MessageRecord(id="4", session_id=sid, role="assistant", content="a1"),
        MessageRecord(id="5", session_id=sid, role="user", content="u2"),
        MessageRecord(id="6", session_id=sid, role="assistant", content="a2"),
    ]
    assert needs_trimming(messages, max_turns=2, max_tokens=10_000)
    assert not needs_trimming(messages, max_turns=5, max_tokens=10_000)


def test_compress_with_summary_keeps_recent_turns() -> None:
    sid = "s"
    messages = [
        MessageRecord(id="1", session_id=sid, role="user", content="old-u0"),
        MessageRecord(id="2", session_id=sid, role="assistant", content="old-a0"),
        MessageRecord(id="3", session_id=sid, role="user", content="old-u1"),
        MessageRecord(id="4", session_id=sid, role="assistant", content="old-a1"),
        MessageRecord(id="5", session_id=sid, role="user", content="recent-u"),
        MessageRecord(id="6", session_id=sid, role="assistant", content="recent-a"),
    ]
    fake = FakeContextSummarizer()
    stored: list[str] = []
    ctx = compress_with_summary(
        messages,
        session_id=sid,
        existing_summary=None,
        summarizer=fake,
        max_turns=4,
        max_tokens=10_000,
        keep_recent_turns=1,
        on_summary=stored.append,
    )
    assert len(fake.calls) == 1
    assert stored == ["压缩摘要:old-u0|old-a0|old-u1|old-a1"]
    assert ctx[0].content.startswith(SUMMARY_MESSAGE_PREFIX)
    assert [m.content for m in ctx[1:]] == ["recent-u", "recent-a"]


def test_get_trimmed_context_off_uses_trim_only() -> None:
    repo = _MemorySessionRepository()
    fake = FakeContextSummarizer()
    manager = create_conversation_manager(
        repo,
        max_context_turns=2,
        max_context_tokens=10_000,
        summarizer=fake,
        context_summary_enabled=False,
    )
    sid = manager.create_session("off")
    _seed_turns(manager, sid, turn_count=4)
    ctx = manager.get_trimmed_context(sid)
    assert len(ctx) == 4
    assert ctx[0].content == "u2"
    assert fake.calls == []


def test_get_trimmed_context_on_compresses_old_turns() -> None:
    repo = _MemorySessionRepository()
    fake = FakeContextSummarizer()
    manager = create_conversation_manager(
        repo,
        max_context_turns=2,
        max_context_tokens=10_000,
        summarizer=fake,
        context_summary_enabled=True,
        context_summary_keep_recent_turns=1,
    )
    sid = manager.create_session("on")
    _seed_turns(manager, sid, turn_count=4)
    ctx = manager.get_trimmed_context(sid)
    assert len(fake.calls) == 1
    assert ctx[0].content.startswith(SUMMARY_MESSAGE_PREFIX)
    assert [m.content for m in ctx[1:]] == ["u3", "a3"]
    session = repo.get_session(sid)
    assert session is not None
    assert session.summary is not None
    assert session.summary.startswith("压缩摘要:")


def test_get_trimmed_context_within_budget_unchanged() -> None:
    repo = _MemorySessionRepository()
    fake = FakeContextSummarizer()
    manager = create_conversation_manager(
        repo,
        max_context_turns=10,
        max_context_tokens=10_000,
        summarizer=fake,
        context_summary_enabled=True,
    )
    sid = manager.create_session("small")
    _seed_turns(manager, sid, turn_count=2)
    ctx = manager.get_trimmed_context(sid)
    assert len(ctx) == 4
    assert fake.calls == []


def test_llm_context_summarizer_uses_fake_llm() -> None:
    class _SummarizeLLM:
        def __init__(self) -> None:
            self.last_messages: list | None = None

        async def chat(self, messages: list) -> str:
            self.last_messages = messages
            return "用户讨论了 AHP。"

        async def chat_stream(self, messages: list):  # noqa: ANN201
            if False:
                yield ""

    llm = _SummarizeLLM()
    summarizer = LlmContextSummarizer(llm)
    sid = "s"
    messages = [
        MessageRecord(id="1", session_id=sid, role="user", content="什么是 AHP？"),
        MessageRecord(id="2", session_id=sid, role="assistant", content="层次分析法。"),
    ]
    text = summarizer.summarize(messages)
    assert text == "用户讨论了 AHP。"
    assert llm.last_messages is not None
    assert "会话摘要" in llm.last_messages[0].content


def test_create_context_summarizer_factory() -> None:
    llm = FakeLLM(tokens=["ok"])
    summarizer = create_context_summarizer(llm)
    assert isinstance(summarizer, IContextSummarizer)


def test_di_default_summary_disabled() -> None:
    reset_container()
    reset_settings()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.conversation is not None
    assert deps.conversation.summarizer is None
    assert deps.conversation.context_summary_enabled is False
    reset_container()
    monkeypatch.undo()


def test_di_wires_summarizer_when_enabled() -> None:
    reset_container()
    reset_settings()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    monkeypatch.setenv("CONTEXT_SUMMARY_ENABLED", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.conversation is not None
    assert deps.conversation.context_summary_enabled is True
    assert isinstance(deps.conversation.summarizer, LlmContextSummarizer)
    reset_container()
    monkeypatch.undo()


@pytest.fixture
def session_factory(tmp_path: Path) -> sessionmaker[Session]:
    db_path = tmp_path / "im14.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    init_database(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def test_sql_session_repo_persists_summary(
    session_factory: sessionmaker[Session],
) -> None:
    repo = SqlSessionRepository(session_factory)
    sid = repo.create_session("db")
    repo.update_session_summary(sid, "持久化摘要")
    meta = repo.get_session(sid)
    assert meta is not None
    assert meta.summary == "持久化摘要"


def test_split_into_turns_groups_user_led() -> None:
    sid = "s"
    messages = [
        MessageRecord(id="1", session_id=sid, role="user", content="u0"),
        MessageRecord(id="2", session_id=sid, role="assistant", content="a0"),
        MessageRecord(id="3", session_id=sid, role="user", content="u1"),
    ]
    turns = split_into_turns(messages)
    assert len(turns) == 2
    assert turns[0][0].content == "u0"
    assert turns[1][0].content == "u1"


def test_memory_repo_satisfies_protocol() -> None:
    assert isinstance(_MemorySessionRepository(), ISessionRepository)
