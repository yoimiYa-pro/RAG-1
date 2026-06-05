"""M9 DeepSeek LLM client tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.config import reset_settings
from app.dependencies import get_container, reset_container
from app.exceptions import ExternalServiceError
from app.interfaces import ILLMClient
from app.schemas.types import ChatMessage
from app.services.llm_deepseek import (
    DeepSeekLLMClient,
    chat_messages_to_langchain,
    invoke_with_retry,
    message_chunk_to_text,
    message_to_text,
)


@pytest.fixture
def mock_chat_model() -> MagicMock:
    return MagicMock(spec=ChatOpenAI)


@pytest.fixture
def llm_client(mock_chat_model: MagicMock) -> DeepSeekLLMClient:
    return DeepSeekLLMClient(model=mock_chat_model, max_retries=2)


def test_chat_messages_to_langchain_roles() -> None:
    lc = chat_messages_to_langchain(
        [
            ChatMessage(role="system", content="sys"),
            ChatMessage(role="user", content="hi"),
            ChatMessage(role="assistant", content="bye"),
        ]
    )
    assert isinstance(lc[0], SystemMessage)
    assert isinstance(lc[1], HumanMessage)
    assert isinstance(lc[2], AIMessage)
    assert lc[1].content == "hi"


def test_message_to_text_and_chunk_helpers() -> None:
    assert message_to_text(AIMessage(content="full")) == "full"
    assert message_to_text(AIMessage(content=[])) == ""
    assert message_chunk_to_text(AIMessageChunk(content="tok")) == "tok"
    assert message_chunk_to_text(AIMessageChunk(content=[])) == ""


@pytest.mark.asyncio
async def test_chat_returns_model_text(
    llm_client: DeepSeekLLMClient,
    mock_chat_model: MagicMock,
) -> None:
    mock_chat_model.ainvoke = AsyncMock(return_value=AIMessage(content="你好，世界"))
    result = await llm_client.chat([ChatMessage(role="user", content="问")])
    assert result == "你好，世界"
    mock_chat_model.ainvoke.assert_awaited_once()
    sent = mock_chat_model.ainvoke.await_args.args[0]
    assert isinstance(sent[0], HumanMessage)
    assert sent[0].content == "问"


@pytest.mark.asyncio
async def test_chat_retries_on_transient_error(
    llm_client: DeepSeekLLMClient,
    mock_chat_model: MagicMock,
) -> None:
    mock_chat_model.ainvoke = AsyncMock(
        side_effect=[ConnectionError("down"), AIMessage(content="ok")],
    )
    result = await llm_client.chat([ChatMessage(role="user", content="q")])
    assert result == "ok"
    assert mock_chat_model.ainvoke.await_count == 2


@pytest.mark.asyncio
async def test_chat_maps_non_retryable_to_external_service(
    llm_client: DeepSeekLLMClient,
    mock_chat_model: MagicMock,
) -> None:
    mock_chat_model.ainvoke = AsyncMock(side_effect=ValueError("bad request"))
    with pytest.raises(ExternalServiceError) as exc_info:
        await llm_client.chat([ChatMessage(role="user", content="q")])
    assert exc_info.value.detail == "ValueError"


@pytest.mark.asyncio
async def test_chat_maps_unexpected_response_type(
    llm_client: DeepSeekLLMClient,
    mock_chat_model: MagicMock,
) -> None:
    mock_chat_model.ainvoke = AsyncMock(return_value=HumanMessage(content="not ai"))
    with pytest.raises(ExternalServiceError) as exc_info:
        await llm_client.chat([ChatMessage(role="user", content="q")])
    assert exc_info.value.detail == "TypeError"


@pytest.mark.asyncio
async def test_chat_stream_yields_tokens_in_order(
    llm_client: DeepSeekLLMClient,
    mock_chat_model: MagicMock,
) -> None:
    async def fake_astream(_messages: list[Any]) -> AsyncIterator[AIMessageChunk]:
        for token in ["你", "好", ""]:
            yield AIMessageChunk(content=token)

    mock_chat_model.astream = fake_astream
    tokens: list[str] = []
    async for piece in llm_client.chat_stream([ChatMessage(role="user", content="问")]):
        tokens.append(piece)
    assert tokens == ["你", "好"]


@pytest.mark.asyncio
async def test_chat_stream_maps_errors(
    llm_client: DeepSeekLLMClient,
    mock_chat_model: MagicMock,
) -> None:
    async def failing_astream(_messages: list[Any]) -> AsyncIterator[AIMessageChunk]:
        raise TimeoutError("slow")
        yield AIMessageChunk(content="x")  # pragma: no cover

    mock_chat_model.astream = failing_astream
    with pytest.raises(ExternalServiceError) as exc_info:
        async for _ in llm_client.chat_stream([ChatMessage(role="user", content="q")]):
            pass
    assert exc_info.value.detail == "TimeoutError"


def test_runtime_checkable_protocol(llm_client: DeepSeekLLMClient) -> None:
    assert isinstance(llm_client, ILLMClient)


@pytest.mark.asyncio
async def test_invoke_with_retry_exhausts() -> None:
    calls = 0

    async def always_fail() -> str:
        nonlocal calls
        calls += 1
        raise ConnectionError("x")

    with pytest.raises(ConnectionError):
        await invoke_with_retry(always_fail, max_retries=2)
    assert calls == 2


@pytest.mark.asyncio
async def test_invoke_with_retry_non_retryable_raises_immediately() -> None:
    calls = 0

    async def fail() -> None:
        nonlocal calls
        calls += 1
        raise ValueError("no retry")

    with pytest.raises(ValueError):
        await invoke_with_retry(fail, max_retries=3)
    assert calls == 1


def test_build_model_from_settings() -> None:
    client = DeepSeekLLMClient(
        api_key="sk-test",
        base_url="https://api.example.com/v1",
        model_name="deepseek-chat",
    )
    assert client._model.model_name == "deepseek-chat"  # noqa: SLF001


def test_di_wires_llm_client(monkeypatch: pytest.MonkeyPatch) -> None:
    mock_model = MagicMock(spec=ChatOpenAI)

    def factory(**kwargs: Any) -> DeepSeekLLMClient:
        return DeepSeekLLMClient(model=mock_model, **kwargs)

    monkeypatch.setattr("app.dependencies.create_llm_client", lambda _s, **kw: factory(**kw))
    reset_settings()
    reset_container()
    container = get_container()
    assert container.llm_client is not None
    assert isinstance(container.llm_client, DeepSeekLLMClient)


@pytest.mark.asyncio
async def test_chat_stream_skips_non_chunk_items(
    llm_client: DeepSeekLLMClient,
    mock_chat_model: MagicMock,
) -> None:
    async def mixed_astream(_messages: list[Any]) -> AsyncIterator[object]:
        yield AIMessageChunk(content="a")
        yield HumanMessage(content="ignored")
        yield AIMessageChunk(content="b")

    mock_chat_model.astream = mixed_astream
    tokens = [t async for t in llm_client.chat_stream([ChatMessage(role="user", content="q")])]
    assert tokens == ["a", "b"]


def test_is_retryable_by_exception_name() -> None:
    from app.services import llm_deepseek as mod

    class APIConnectionError(Exception):
        pass

    assert mod._is_retryable(APIConnectionError()) is True


@pytest.mark.asyncio
async def test_health_reports_llm_wired(
    client: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from httpx import AsyncClient

    mock_model = MagicMock(spec=ChatOpenAI)
    monkeypatch.setattr(
        "app.dependencies.create_llm_client",
        lambda _s, **kwargs: DeepSeekLLMClient(model=mock_model, **kwargs),
    )
    reset_settings()
    get_container()

    assert isinstance(client, AsyncClient)
    response = await client.get("/health")
    body = response.json()
    assert body["services_wired"]["llm_client"] is True


@pytest.mark.integration
@pytest.mark.asyncio
async def test_real_deepseek_chat_optional() -> None:
    """Optional live call; run with ``pytest -m integration`` and valid API key."""
    import os

    api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not api_key:
        pytest.skip("DEEPSEEK_API_KEY not set")
    llm = DeepSeekLLMClient(api_key=api_key)
    reply = await llm.chat([ChatMessage(role="user", content="回复一个字：好")])
    assert reply.strip()
