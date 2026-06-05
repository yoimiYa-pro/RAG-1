"""Session title derivation from conversation content."""

from __future__ import annotations

import logging
import re

from app.interfaces import ILLMClient
from app.schemas.types import ChatMessage, MessageRecord

logger = logging.getLogger(__name__)

MAX_SESSION_TITLE_LEN = 24
PLACEHOLDER_TITLES = frozenset({"新会话", "未命名会话"})
MAX_CONTEXT_CHARS = 800
MAX_TURNS_FOR_TITLE = 3

TITLE_SYSTEM_PROMPT = (
    "你是会话标题生成器。根据下面的最近对话，生成一个概括主题的极短中文标题，"
    f"不超过{MAX_SESSION_TITLE_LEN}个字，只输出标题本身，不要引号、标点或解释。"
)


def is_auto_rename_title(_title: str | None, *, title_manual: bool) -> bool:
    """True when the session title may be updated automatically each turn."""
    return not title_manual


def normalize_title(raw: str, *, fallback: str, max_len: int = MAX_SESSION_TITLE_LEN) -> str:
    """Clean model output and enforce length."""
    text = raw.strip().strip("\"'“”‘’「」《》[]()（）")
    text = re.sub(r"\s+", " ", text)
    if not text:
        return truncate_title(fallback, max_len=max_len)
    return truncate_title(text, max_len=max_len)


def truncate_title(text: str, *, max_len: int = MAX_SESSION_TITLE_LEN) -> str:
    """Trim to max length; append ellipsis when truncated."""
    cleaned = re.sub(r"\s+", " ", text.strip())
    if not cleaned:
        return "新会话"
    if len(cleaned) <= max_len:
        return cleaned
    if max_len <= 1:
        return cleaned[:max_len]
    return cleaned[: max_len - 1].rstrip() + "…"


def derive_title_from_question(question: str, *, max_len: int = MAX_SESSION_TITLE_LEN) -> str:
    """Offline fallback: use the latest user question as a short title."""
    q = re.sub(r"\s+", " ", question.strip())
    q = q.rstrip("?？!！。.…")
    return truncate_title(q or "新会话", max_len=max_len)


def build_conversation_excerpt(
    messages: list[MessageRecord],
    *,
    max_turns: int = MAX_TURNS_FOR_TITLE,
    max_chars: int = MAX_CONTEXT_CHARS,
) -> str:
    """Build a short text summary of recent user/assistant turns for title generation."""
    turns: list[tuple[str, str]] = []
    pending_user: str | None = None
    for msg in messages:
        if msg.role == "user":
            if pending_user is not None:
                turns.append((pending_user, ""))
            pending_user = msg.content.strip()
        elif msg.role == "assistant" and pending_user is not None:
            assistant = msg.content.strip()
            if len(assistant) > 200:
                assistant = assistant[:200] + "…"
            turns.append((pending_user, assistant))
            pending_user = None
    if pending_user is not None:
        turns.append((pending_user, ""))

    recent = turns[-max_turns:] if max_turns > 0 else turns
    lines: list[str] = []
    total = 0
    for user_text, assistant_text in recent:
        line = f"用户：{user_text}"
        if assistant_text:
            line += f"\n助手：{assistant_text}"
        if total + len(line) > max_chars:
            break
        lines.append(line)
        total += len(line)
    return "\n\n".join(lines)


def derive_title_from_messages(
    messages: list[MessageRecord],
    *,
    max_len: int = MAX_SESSION_TITLE_LEN,
) -> str:
    """Fallback title from the latest user message in history."""
    for msg in reversed(messages):
        if msg.role == "user" and msg.content.strip():
            return derive_title_from_question(msg.content, max_len=max_len)
    return "新会话"


async def generate_session_title(llm: ILLMClient, question: str) -> str:
    """Generate a short title from a single question (legacy helper)."""
    return await generate_session_title_from_conversation(
        llm,
        [
            MessageRecord(
                id="x",
                session_id="x",
                role="user",
                content=question,
            )
        ],
    )


async def generate_session_title_from_conversation(
    llm: ILLMClient,
    messages: list[MessageRecord],
) -> str:
    """Generate a short title from recent conversation via LLM."""
    fallback = derive_title_from_messages(messages)
    excerpt = build_conversation_excerpt(messages)
    if not excerpt.strip():
        return fallback
    try:
        raw = await llm.chat(
            [
                ChatMessage(role="system", content=TITLE_SYSTEM_PROMPT),
                ChatMessage(role="user", content=excerpt),
            ]
        )
        return normalize_title(raw, fallback=fallback)
    except Exception:
        logger.warning("session title LLM failed, using fallback", exc_info=True)
        return fallback
