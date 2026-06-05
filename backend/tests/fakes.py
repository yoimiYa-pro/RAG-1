"""Shared test doubles for offline and integration tests."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from app.exceptions import AppError
from app.schemas.types import ChatMessage


class FakeLLM:
    """Fixed-token stream for offline answer_stream tests."""

    def __init__(
        self,
        tokens: list[str] | None = None,
        *,
        fail: bool = False,
    ) -> None:
        self._tokens = tokens if tokens is not None else ["答", "案"]
        self._fail = fail
        self.last_messages: list[ChatMessage] | None = None

    async def chat(self, messages: list[ChatMessage]) -> str:
        self.last_messages = messages
        if messages and "追问建议" in messages[0].content:
            return "延伸问题一\n延伸问题二\n延伸问题三"
        if messages and "标题" in messages[0].content:
            return "层次分析法简介"
        return "".join(self._tokens)

    async def chat_stream(
        self,
        messages: list[ChatMessage],
    ) -> AsyncGenerator[str, None]:
        self.last_messages = messages
        if self._fail:
            raise AppError("llm_error", "模型不可用", status_code=502)
        for piece in self._tokens:
            yield piece
