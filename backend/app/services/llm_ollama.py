"""Ollama LLM client via OpenAI-compatible API (IM25)."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING

from langchain_openai import ChatOpenAI

from app.schemas.types import ChatMessage
from app.services.llm_deepseek import (
    DEFAULT_MAX_RETRIES,
    DEFAULT_TIMEOUT_SEC,
    DeepSeekLLMClient,
)

if TYPE_CHECKING:
    from app.interfaces.metrics_sink import IMetricsSink

_DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434/v1"
_DEFAULT_OLLAMA_MODEL = "llama3.2"


class OllamaLLMClient:
    """ILLMClient for local Ollama (OpenAI-compatible /v1 endpoint)."""

    def __init__(
        self,
        model: ChatOpenAI | None = None,
        *,
        base_url: str = _DEFAULT_OLLAMA_BASE_URL,
        model_name: str = _DEFAULT_OLLAMA_MODEL,
        timeout: float = DEFAULT_TIMEOUT_SEC,
        max_retries: int = DEFAULT_MAX_RETRIES,
        metrics_sink: IMetricsSink | None = None,
    ) -> None:
        self._client = DeepSeekLLMClient(
            model=model,
            api_key="ollama",
            base_url=base_url,
            model_name=model_name,
            timeout=timeout,
            max_retries=max_retries,
            metrics_sink=metrics_sink,
        )

    async def chat(self, messages: list[ChatMessage]) -> str:
        """Non-streaming chat completion."""
        return await self._client.chat(messages)

    async def chat_stream(self, messages: list[ChatMessage]) -> AsyncGenerator[str, None]:
        """Stream chat completion tokens."""
        async for token in self._client.chat_stream(messages):
            yield token
