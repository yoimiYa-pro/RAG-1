"""DeepSeek LLM client via langchain-openai (M9)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import TYPE_CHECKING, TypeVar

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.logging_conf import map_external_exception
from app.schemas.types import ChatMessage
from app.services.metrics import CallMetric, elapsed_ms, safe_record

if TYPE_CHECKING:
    from app.interfaces.metrics_sink import IMetricsSink

DEFAULT_TIMEOUT_SEC = 60.0
DEFAULT_MAX_RETRIES = 3
RETRY_BASE_DELAY_SEC = 0.5

T = TypeVar("T")

_RETRYABLE_TYPES: tuple[type[BaseException], ...] = (
    ConnectionError,
    TimeoutError,
    OSError,
)


def chat_messages_to_langchain(messages: list[ChatMessage]) -> list[BaseMessage]:
    """Convert domain chat messages to LangChain message objects."""
    result: list[BaseMessage] = []
    for msg in messages:
        if msg.role == "system":
            result.append(SystemMessage(content=msg.content))
        elif msg.role == "user":
            result.append(HumanMessage(content=msg.content))
        else:
            result.append(AIMessage(content=msg.content))
    return result


def message_chunk_to_text(chunk: AIMessageChunk) -> str:
    """Extract textual token from a streaming chunk."""
    content = chunk.content
    if isinstance(content, str):
        return content
    return ""


def message_to_text(message: AIMessage) -> str:
    """Extract full text from a non-streaming response."""
    content = message.content
    if isinstance(content, str):
        return content
    return ""


def extract_token_usage(message: AIMessage | AIMessageChunk) -> tuple[int | None, int | None]:
    """Read prompt/completion token counts from LangChain response metadata."""
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    usage = getattr(message, "usage_metadata", None)
    if isinstance(usage, dict) and usage:
        raw_prompt = usage.get("input_tokens", usage.get("prompt_tokens"))
        raw_completion = usage.get("output_tokens", usage.get("completion_tokens"))
        if raw_prompt is not None:
            prompt_tokens = int(raw_prompt)
        if raw_completion is not None:
            completion_tokens = int(raw_completion)
        return prompt_tokens, completion_tokens
    meta = getattr(message, "response_metadata", None)
    if isinstance(meta, dict):
        token_usage = meta.get("token_usage")
        if isinstance(token_usage, dict):
            raw_prompt = token_usage.get("prompt_tokens")
            raw_completion = token_usage.get("completion_tokens")
            if raw_prompt is not None:
                prompt_tokens = int(raw_prompt)
            if raw_completion is not None:
                completion_tokens = int(raw_completion)
    return prompt_tokens, completion_tokens


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, _RETRYABLE_TYPES):
        return True
    name = type(exc).__name__
    return name in {
        "APIConnectionError",
        "APITimeoutError",
        "ConnectError",
        "ConnectTimeout",
        "ReadTimeout",
        "RemoteProtocolError",
    }


async def invoke_with_retry(
    operation: Callable[[], Awaitable[T]],
    *,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> T:
    """Run an async operation with exponential backoff on transient failures."""
    last_exc: BaseException | None = None
    for attempt in range(max_retries):
        try:
            return await operation()
        except BaseException as exc:
            if not _is_retryable(exc) or attempt >= max_retries - 1:
                raise
            last_exc = exc
            await asyncio.sleep(RETRY_BASE_DELAY_SEC * (2**attempt))
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("invoke_with_retry exhausted without result")


class DeepSeekLLMClient:
    """ILLMClient implementation backed by DeepSeek (OpenAI-compatible API)."""

    def __init__(
        self,
        model: ChatOpenAI | None = None,
        *,
        api_key: str = "",
        base_url: str = "https://api.deepseek.com/v1",
        model_name: str = "deepseek-chat",
        timeout: float = DEFAULT_TIMEOUT_SEC,
        max_retries: int = DEFAULT_MAX_RETRIES,
        metrics_sink: IMetricsSink | None = None,
    ) -> None:
        self._max_retries = max_retries
        self._metrics_sink = metrics_sink
        secret_key: SecretStr | None = SecretStr(api_key) if api_key else None
        self._model = model or ChatOpenAI(
            model=model_name,
            api_key=secret_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=0,
        )

    async def chat(self, messages: list[ChatMessage]) -> str:
        """Non-streaming chat completion."""
        lc_messages = chat_messages_to_langchain(messages)
        track_metrics = self._metrics_sink is not None
        started = time.perf_counter() if track_metrics else 0.0

        async def _invoke() -> AIMessage:
            result = await self._model.ainvoke(lc_messages)
            if not isinstance(result, AIMessage):
                msg = f"unexpected response type: {type(result).__name__}"
                raise TypeError(msg)
            return result

        try:
            response = await invoke_with_retry(_invoke, max_retries=self._max_retries)
            if track_metrics:
                prompt_tokens, completion_tokens = extract_token_usage(response)
                safe_record(
                    self._metrics_sink,
                    CallMetric(
                        op="chat",
                        duration_ms=elapsed_ms(started),
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                    ),
                )
            return message_to_text(response)
        except Exception as exc:
            raise map_external_exception(exc) from exc

    async def chat_stream(self, messages: list[ChatMessage]) -> AsyncGenerator[str, None]:
        """Stream chat completion tokens."""
        lc_messages = chat_messages_to_langchain(messages)
        track_metrics = self._metrics_sink is not None
        started = time.perf_counter() if track_metrics else 0.0
        last_chunk: AIMessageChunk | None = None
        try:
            async for chunk in self._model.astream(lc_messages):
                if isinstance(chunk, AIMessageChunk):
                    last_chunk = chunk
                    text = message_chunk_to_text(chunk)
                    if text:
                        yield text
        except Exception as exc:
            raise map_external_exception(exc) from exc
        finally:
            if track_metrics:
                prompt_tokens: int | None = None
                completion_tokens: int | None = None
                if last_chunk is not None:
                    prompt_tokens, completion_tokens = extract_token_usage(last_chunk)
                safe_record(
                    self._metrics_sink,
                    CallMetric(
                        op="chat_stream",
                        duration_ms=elapsed_ms(started),
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                    ),
                )
