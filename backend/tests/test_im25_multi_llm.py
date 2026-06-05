"""IM25 multi-LLM provider (DeepSeek / Ollama) tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_openai import ChatOpenAI

from app.config import Settings, reset_settings
from app.dependencies import get_container, reset_container
from app.interfaces import ILLMClient
from app.schemas.types import ChatMessage
from app.services.llm_deepseek import DeepSeekLLMClient
from app.services.llm_factory import create_llm_client
from app.services.llm_ollama import OllamaLLMClient


@pytest.fixture
def mock_chat_model() -> MagicMock:
    return MagicMock(spec=ChatOpenAI)


@pytest.fixture
def ollama_client(mock_chat_model: MagicMock) -> OllamaLLMClient:
    return OllamaLLMClient(model=mock_chat_model, max_retries=1)


def test_create_llm_client_defaults_to_deepseek() -> None:
    client = create_llm_client(Settings(llm_provider="deepseek"))
    assert isinstance(client, DeepSeekLLMClient)


def test_create_llm_client_ollama_provider() -> None:
    client = create_llm_client(
        Settings(
            llm_provider="ollama",
            ollama_base_url="http://127.0.0.1:11434/v1",
            ollama_model="qwen2.5",
        ),
    )
    assert isinstance(client, OllamaLLMClient)
    assert client._client._model.model_name == "qwen2.5"  # noqa: SLF001


def test_create_llm_client_unknown_provider_falls_back_to_deepseek() -> None:
    client = create_llm_client(Settings(llm_provider="unknown-vendor"))
    assert isinstance(client, DeepSeekLLMClient)


def test_runtime_checkable_protocol_deepseek() -> None:
    client = DeepSeekLLMClient(api_key="k", base_url="https://api.example.com/v1")
    assert isinstance(client, ILLMClient)


def test_runtime_checkable_protocol_ollama(ollama_client: OllamaLLMClient) -> None:
    assert isinstance(ollama_client, ILLMClient)


@pytest.mark.asyncio
async def test_ollama_chat_delegates_to_inner(
    ollama_client: OllamaLLMClient,
    mock_chat_model: MagicMock,
) -> None:
    mock_chat_model.ainvoke = AsyncMock(return_value=AIMessage(content="本地回复"))
    result = await ollama_client.chat([ChatMessage(role="user", content="问")])
    assert result == "本地回复"


@pytest.mark.asyncio
async def test_ollama_chat_stream_yields_tokens(
    ollama_client: OllamaLLMClient,
    mock_chat_model: MagicMock,
) -> None:
    async def stream(_messages: list[Any]) -> AsyncIterator[AIMessageChunk]:
        yield AIMessageChunk(content="你")
        yield AIMessageChunk(content="好")

    mock_chat_model.astream = stream
    tokens = [t async for t in ollama_client.chat_stream([ChatMessage(role="user", content="q")])]
    assert tokens == ["你", "好"]


def test_di_wires_deepseek_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    mock_model = MagicMock(spec=ChatOpenAI)

    def factory(settings: Any, **kwargs: Any) -> DeepSeekLLMClient:
        return DeepSeekLLMClient(model=mock_model, **kwargs)

    monkeypatch.setattr("app.dependencies.create_llm_client", factory)
    reset_settings()
    reset_container()
    container = get_container()
    assert isinstance(container.llm_client, DeepSeekLLMClient)


def test_di_wires_ollama_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "mistral")
    reset_settings()
    reset_container()
    container = get_container()
    assert isinstance(container.llm_client, OllamaLLMClient)
    assert container.llm_client._client._model.model_name == "mistral"  # noqa: SLF001
