"""LLM client interface."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Protocol, runtime_checkable

from app.schemas.types import ChatMessage


@runtime_checkable
class ILLMClient(Protocol):
    """Large language model chat interface."""

    def chat_stream(self, messages: list[ChatMessage]) -> AsyncGenerator[str, None]:
        """Stream chat completion tokens."""
        ...

    async def chat(self, messages: list[ChatMessage]) -> str:
        """Non-streaming chat completion."""
        ...
