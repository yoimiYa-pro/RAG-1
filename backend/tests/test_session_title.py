"""Session title helpers."""

from __future__ import annotations

import pytest

from app.schemas.types import MessageRecord
from app.services.session_title import (
    build_conversation_excerpt,
    derive_title_from_question,
    is_auto_rename_title,
    normalize_title,
    truncate_title,
)


def test_is_auto_rename_title() -> None:
    assert is_auto_rename_title("新会话", title_manual=False) is True
    assert is_auto_rename_title("AHP 方法", title_manual=False) is True
    assert is_auto_rename_title("任意标题", title_manual=True) is False


def test_derive_title_from_question() -> None:
    assert derive_title_from_question("什么是 RAG？") == "什么是 RAG"
    long_q = "这是一段很长的问题" * 5
    title = derive_title_from_question(long_q)
    assert len(title) <= 24
    assert title.endswith("…")


def test_truncate_title() -> None:
    assert truncate_title("短标题") == "短标题"
    assert len(truncate_title("x" * 40)) == 24


def test_build_conversation_excerpt() -> None:
    excerpt = build_conversation_excerpt(
        [
            MessageRecord(id="1", session_id="s", role="user", content="问题一"),
            MessageRecord(id="2", session_id="s", role="assistant", content="回答一"),
            MessageRecord(id="3", session_id="s", role="user", content="问题二"),
        ]
    )
    assert "问题一" in excerpt
    assert "问题二" in excerpt


def test_normalize_title_strips_quotes() -> None:
    assert normalize_title('"测试标题"', fallback="fb") == "测试标题"


@pytest.mark.asyncio
async def test_generate_session_title_uses_llm() -> None:
    from app.schemas.types import ChatMessage
    from app.services.session_title import generate_session_title

    class _Llm:
        async def chat(self, messages: list[ChatMessage]) -> str:
            assert messages[0].role == "system"
            return "层次分析法简介"

        async def chat_stream(self, messages: list[ChatMessage]):
            yield "x"

    title = await generate_session_title(_Llm(), "什么是 AHP？")
    assert title == "层次分析法简介"
