"""Session and multi-turn context management (M5)."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol, runtime_checkable

from app.interfaces import ISessionRepository
from app.schemas.types import MessageRecord, MessageRole, SessionMeta

logger = logging.getLogger(__name__)

SUMMARY_MESSAGE_PREFIX = "[对话摘要] "
SUMMARY_MESSAGE_ID = "__context_summary__"


def estimate_tokens(text: str) -> int:
    """Rough token estimate for MVP context budgeting (chars / 4)."""
    return max(1, len(text) // 4)


@runtime_checkable
class IContextSummarizer(Protocol):
    """Extension point for summary-based context compression (IM14)."""

    def summarize(
        self,
        messages: list[MessageRecord],
        *,
        existing_summary: str | None = None,
    ) -> str:
        """Compress older messages into a short summary string."""
        ...


def split_into_turns(messages: list[MessageRecord]) -> list[list[MessageRecord]]:
    """Group chronological messages into user-led turns."""
    if not messages:
        return []

    turns: list[list[MessageRecord]] = []
    current: list[MessageRecord] = []
    for msg in messages:
        if msg.role == "user":
            if current:
                turns.append(current)
            current = [msg]
        else:
            if current:
                current.append(msg)
            else:
                current = [msg]
    if current:
        turns.append(current)
    return turns


def total_tokens(msgs: list[MessageRecord]) -> int:
    """Sum estimated tokens for a message list."""
    return sum(estimate_tokens(m.content) for m in msgs)


def needs_trimming(
    messages: list[MessageRecord],
    *,
    max_turns: int,
    max_tokens: int,
) -> bool:
    """True when turn or token budget would drop content."""
    if not messages:
        return False
    turns = split_into_turns(messages)
    if max_turns > 0 and len(turns) > max_turns:
        return True
    return max_tokens > 0 and total_tokens(messages) > max_tokens


def trim_messages(
    messages: list[MessageRecord],
    *,
    max_turns: int,
    max_tokens: int,
) -> list[MessageRecord]:
    """Keep recent turns within turn and token budgets; drop oldest first."""
    if not messages:
        return []

    turns = split_into_turns(messages)
    selected_turns = turns[-max_turns:] if max_turns > 0 else []
    trimmed: list[MessageRecord] = [m for turn in selected_turns for m in turn]

    while trimmed and max_tokens > 0 and total_tokens(trimmed) > max_tokens:
        trimmed.pop(0)
    return trimmed


def compress_with_summary(
    messages: list[MessageRecord],
    *,
    session_id: str,
    existing_summary: str | None,
    summarizer: IContextSummarizer,
    max_turns: int,
    max_tokens: int,
    keep_recent_turns: int,
    on_summary: Callable[[str], None] | None = None,
) -> list[MessageRecord]:
    """Replace older turns with one summary message plus recent turns."""
    turns = split_into_turns(messages)
    keep = keep_recent_turns
    if max_turns > 0:
        keep = min(keep, max_turns)
    keep = max(1, keep)

    if len(turns) <= keep:
        return trim_messages(messages, max_turns=max_turns, max_tokens=max_tokens)

    old_messages = [m for turn in turns[:-keep] for m in turn]
    recent_flat = [m for turn in turns[-keep:] for m in turn]

    try:
        new_summary = summarizer.summarize(old_messages, existing_summary=existing_summary)
    except Exception:
        logger.warning("context summarizer failed; falling back to trim", exc_info=True)
        return trim_messages(messages, max_turns=max_turns, max_tokens=max_tokens)

    new_summary = new_summary.strip()
    if not new_summary:
        return trim_messages(messages, max_turns=max_turns, max_tokens=max_tokens)

    if on_summary is not None:
        on_summary(new_summary)

    summary_msg = MessageRecord(
        id=SUMMARY_MESSAGE_ID,
        session_id=session_id,
        role="assistant",
        content=f"{SUMMARY_MESSAGE_PREFIX}{new_summary}",
    )
    recent_budget = max_tokens
    if max_tokens > 0:
        summary_tokens = estimate_tokens(summary_msg.content)
        recent_budget = max(1, max_tokens - summary_tokens)
    trimmed_recent = trim_messages(
        recent_flat,
        max_turns=keep,
        max_tokens=recent_budget,
    )
    return [summary_msg, *trimmed_recent]


class ConversationManager:
    """Session CRUD and context trimming for RAG orchestration."""

    def __init__(
        self,
        session_repo: ISessionRepository,
        *,
        max_context_turns: int = 10,
        max_context_tokens: int = 8000,
        summarizer: IContextSummarizer | None = None,
        context_summary_enabled: bool = False,
        context_summary_keep_recent_turns: int = 4,
    ) -> None:
        self._repo = session_repo
        self._max_context_turns = max_context_turns
        self._max_context_tokens = max_context_tokens
        self._summarizer = summarizer
        self._context_summary_enabled = context_summary_enabled
        self._context_summary_keep_recent_turns = context_summary_keep_recent_turns

    @property
    def summarizer(self) -> IContextSummarizer | None:
        """Optional summary-based compression (IM14)."""
        return self._summarizer

    @property
    def context_summary_enabled(self) -> bool:
        """Whether summary compression is active."""
        return self._context_summary_enabled

    def create_session(self, title: str | None = None) -> str:
        return self._repo.create_session(title)

    def list_sessions(self, *, archived: bool = False) -> list[SessionMeta]:
        return self._repo.list_sessions(archived=archived)

    def get_session(self, session_id: str) -> SessionMeta | None:
        return self._repo.get_session(session_id)

    def update_session_title(
        self,
        session_id: str,
        title: str,
        *,
        manual: bool = False,
    ) -> None:
        self._repo.update_session_title(session_id, title, manual=manual)

    def set_session_archived(self, session_id: str, *, archived: bool) -> None:
        self._repo.set_session_archived(session_id, archived=archived)

    def delete_session(self, session_id: str) -> None:
        self._repo.delete_session(session_id)

    def append_message(
        self,
        session_id: str,
        role: MessageRole,
        content: str,
        *,
        citations: list[dict[str, Any]] | None = None,
    ) -> str:
        msg = MessageRecord(
            id=str(uuid.uuid4()),
            session_id=session_id,
            role=role,
            content=content,
            citations=citations,
            created_at=datetime.now(UTC),
        )
        return self._repo.add_message(session_id, msg)

    def get_history(self, session_id: str) -> list[MessageRecord]:
        return self._repo.get_messages(session_id)

    def get_trimmed_context(self, session_id: str) -> list[MessageRecord]:
        """Return history trimmed for LLM context window."""
        messages = self._repo.get_messages(session_id)
        if not messages:
            return []

        max_turns = self._max_context_turns
        max_tokens = self._max_context_tokens
        summarizer = self._summarizer

        use_summary = (
            self._context_summary_enabled
            and summarizer is not None
            and needs_trimming(messages, max_turns=max_turns, max_tokens=max_tokens)
        )
        if not use_summary or summarizer is None:
            return trim_messages(
                messages,
                max_turns=max_turns,
                max_tokens=max_tokens,
            )

        session = self._repo.get_session(session_id)
        existing_summary = session.summary if session is not None else None

        def persist_summary(text: str) -> None:
            self._repo.update_session_summary(session_id, text)

        return compress_with_summary(
            messages,
            session_id=session_id,
            existing_summary=existing_summary,
            summarizer=summarizer,
            max_turns=max_turns,
            max_tokens=max_tokens,
            keep_recent_turns=self._context_summary_keep_recent_turns,
            on_summary=persist_summary,
        )


def create_conversation_manager(
    session_repo: ISessionRepository,
    *,
    max_context_turns: int = 10,
    max_context_tokens: int = 8000,
    summarizer: IContextSummarizer | None = None,
    context_summary_enabled: bool = False,
    context_summary_keep_recent_turns: int = 4,
) -> ConversationManager:
    """Build conversation manager with injectable repository."""
    return ConversationManager(
        session_repo=session_repo,
        max_context_turns=max_context_turns,
        max_context_tokens=max_context_tokens,
        summarizer=summarizer,
        context_summary_enabled=context_summary_enabled,
        context_summary_keep_recent_turns=context_summary_keep_recent_turns,
    )
