"""IM15 call metrics and cost observability tests (offline fakes)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_openai import ChatOpenAI

from app.config import Settings, reset_settings
from app.dependencies import create_dependencies, reset_container
from app.schemas.types import ChatMessage, ScoredChunk, VectorPoint
from app.services.llm_deepseek import DeepSeekLLMClient, extract_token_usage
from app.services.metrics import (
    CallMetric,
    LoggingMetricsSink,
    NullMetricsSink,
    create_metrics_sink,
    safe_record,
)
from app.services.retrieval import RetrievalService


class FakeMetricsSink:
    """Captures recorded metrics for assertions."""

    def __init__(self) -> None:
        self.records: list[CallMetric] = []

    def record(self, metric: CallMetric) -> None:
        self.records.append(metric)


class _FakeEmbedder:
    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


class _FakeVectorStore:
    def __init__(self, chunks: list[ScoredChunk]) -> None:
        self._chunks = chunks

    def upsert(self, points: list[VectorPoint]) -> None:
        pass

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        return self._chunks[:top_k]

    def delete_by_document(self, document_id: str) -> None:
        pass


def _chunk(chunk_id: str) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id,
        document_id="doc-1",
        content=f"text-{chunk_id}",
        score=0.9,
    )


def test_extract_token_usage_from_usage_metadata() -> None:
    message = AIMessage(
        content="hi",
        usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
    )
    prompt, completion = extract_token_usage(message)
    assert prompt == 10
    assert completion == 5


def test_extract_token_usage_from_response_metadata() -> None:
    message = AIMessage(
        content="hi",
        response_metadata={"token_usage": {"prompt_tokens": 3, "completion_tokens": 7}},
    )
    prompt, completion = extract_token_usage(message)
    assert prompt == 3
    assert completion == 7


def test_extract_token_usage_missing_returns_none() -> None:
    message = AIMessage(content="no usage")
    prompt, completion = extract_token_usage(message)
    assert prompt is None
    assert completion is None


def test_create_metrics_sink_disabled_returns_none() -> None:
    settings = Settings(metrics_enabled=False)
    assert create_metrics_sink(settings) is None


def test_create_metrics_sink_enabled_returns_logging_sink() -> None:
    settings = Settings(metrics_enabled=True)
    sink = create_metrics_sink(settings)
    assert isinstance(sink, LoggingMetricsSink)


def test_null_metrics_sink_is_noop() -> None:
    NullMetricsSink().record(
        CallMetric(op="chat", duration_ms=1.0, prompt_tokens=1, completion_tokens=2),
    )


def test_safe_record_swallows_sink_exception(caplog: pytest.LogCaptureFixture) -> None:
    class _BrokenSink:
        def record(self, metric: CallMetric) -> None:
            raise RuntimeError("sink down")

    with caplog.at_level("DEBUG"):
        safe_record(_BrokenSink(), CallMetric(op="chat", duration_ms=1.0))
    assert "metrics record failed" in caplog.text


@pytest.mark.asyncio
async def test_chat_records_metric_with_tokens() -> None:
    sink = FakeMetricsSink()
    mock_model = MagicMock(spec=ChatOpenAI)
    mock_model.ainvoke = AsyncMock(
        return_value=AIMessage(
            content="answer",
            usage_metadata={"input_tokens": 12, "output_tokens": 8, "total_tokens": 20},
        ),
    )
    client = DeepSeekLLMClient(model=mock_model, metrics_sink=sink)
    result = await client.chat([ChatMessage(role="user", content="q")])
    assert result == "answer"
    assert len(sink.records) == 1
    metric = sink.records[0]
    assert metric.op == "chat"
    assert metric.prompt_tokens == 12
    assert metric.completion_tokens == 8
    assert metric.duration_ms >= 0.0
    assert metric.hit_count is None


@pytest.mark.asyncio
async def test_chat_records_metric_without_tokens() -> None:
    sink = FakeMetricsSink()
    mock_model = MagicMock(spec=ChatOpenAI)
    mock_model.ainvoke = AsyncMock(return_value=AIMessage(content="answer"))
    client = DeepSeekLLMClient(model=mock_model, metrics_sink=sink)
    await client.chat([ChatMessage(role="user", content="q")])
    metric = sink.records[0]
    assert metric.prompt_tokens is None
    assert metric.completion_tokens is None


@pytest.mark.asyncio
async def test_chat_stream_records_metric() -> None:
    sink = FakeMetricsSink()
    mock_model = MagicMock(spec=ChatOpenAI)

    async def fake_astream(_messages: list[Any]) -> AsyncIterator[AIMessageChunk]:
        yield AIMessageChunk(content="a")
        yield AIMessageChunk(
            content="",
            usage_metadata={"input_tokens": 4, "output_tokens": 2, "total_tokens": 6},
        )

    mock_model.astream = fake_astream
    client = DeepSeekLLMClient(model=mock_model, metrics_sink=sink)
    tokens = [t async for t in client.chat_stream([ChatMessage(role="user", content="q")])]
    assert tokens == ["a"]
    assert len(sink.records) == 1
    metric = sink.records[0]
    assert metric.op == "chat_stream"
    assert metric.prompt_tokens == 4
    assert metric.completion_tokens == 2


@pytest.mark.asyncio
async def test_chat_without_sink_records_nothing() -> None:
    sink = FakeMetricsSink()
    mock_model = MagicMock(spec=ChatOpenAI)
    mock_model.ainvoke = AsyncMock(return_value=AIMessage(content="answer"))
    client = DeepSeekLLMClient(model=mock_model, metrics_sink=None)
    await client.chat([ChatMessage(role="user", content="q")])
    assert sink.records == []


def test_retrieve_records_hit_count_and_duration() -> None:
    sink = FakeMetricsSink()
    chunks = [_chunk("c1"), _chunk("c2"), _chunk("c3")]
    service = RetrievalService(
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(chunks),
        default_top_k=2,
        metrics_sink=sink,
    )
    result = service.retrieve("query")
    assert len(result) == 2
    assert len(sink.records) == 1
    metric = sink.records[0]
    assert metric.op == "retrieve"
    assert metric.hit_count == 2
    assert metric.duration_ms >= 0.0
    assert metric.prompt_tokens is None


def test_retrieve_without_sink_records_nothing() -> None:
    sink = FakeMetricsSink()
    service = RetrievalService(
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore([_chunk("c1")]),
        metrics_sink=None,
    )
    service.retrieve("query")
    assert sink.records == []


def test_di_wires_metrics_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("METRICS_ENABLED", "true")
    reset_settings()
    reset_container()
    deps = create_dependencies()
    assert deps.llm_client is not None
    assert isinstance(deps.llm_client, DeepSeekLLMClient)
    assert deps.llm_client._metrics_sink is not None  # noqa: SLF001
    assert deps.retrieval is not None
    assert deps.retrieval._metrics_sink is not None  # noqa: SLF001


def test_di_skips_metrics_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("METRICS_ENABLED", raising=False)
    reset_settings()
    reset_container()
    deps = create_dependencies()
    assert isinstance(deps.llm_client, DeepSeekLLMClient)
    assert deps.llm_client._metrics_sink is None  # noqa: SLF001
    assert deps.retrieval is not None
    assert deps.retrieval._metrics_sink is None  # noqa: SLF001
