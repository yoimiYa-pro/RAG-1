"""IM03: embedding batching and DashScope rate-limit retry."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import pytest

from app.exceptions import ExternalServiceError
from app.orchestrators.ingestion import create_ingestion_orchestrator
from app.schemas.types import IngestFile, ParsedSegment
from app.services.embedding_batch import embed_in_batches
from app.services.embedding_dashscope import (
    DashScopeEmbeddingBackend,
    invoke_with_retry_sync,
)
from tests.test_m3_ingestion import (
    _FakeFileStore,
    _FakeParser,
    _FakeVectorStore,
    _MemoryDocumentRepository,
)


class _CountingFakeEmbedder:
    """Records each embed_documents call size for batch assertions."""

    def __init__(self) -> None:
        self.call_sizes: list[int] = []
        self._next_index = 0

    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.call_sizes.append(len(texts))
        vectors: list[list[float]] = []
        for _ in texts:
            vectors.append([float(self._next_index), 0.0, 0.0, 0.0])
            self._next_index += 1
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


def test_embed_in_batches_1000_texts_batch_32() -> None:
    embedder = _CountingFakeEmbedder()
    texts = [f"chunk-{i}" for i in range(1000)]
    vectors = embed_in_batches(embedder, texts, batch_size=32)
    assert len(vectors) == 1000
    assert len(embedder.call_sizes) == 32
    assert sum(embedder.call_sizes) == 1000
    assert embedder.call_sizes[-1] == 1000 % 32
    assert [v[0] for v in vectors] == [float(i) for i in range(1000)]


def test_embed_in_batches_empty() -> None:
    embedder = _CountingFakeEmbedder()
    assert embed_in_batches(embedder, [], batch_size=32) == []
    assert embedder.call_sizes == []


def test_embed_in_batches_non_positive_uses_whole_list() -> None:
    embedder = _CountingFakeEmbedder()
    texts = ["a", "b", "c"]
    vectors = embed_in_batches(embedder, texts, batch_size=0)
    assert len(vectors) == 3
    assert embedder.call_sizes == [3]


@dataclass
class _FakeEmbeddingItem:
    index: int
    embedding: list[float]


@dataclass
class _FakeEmbeddingResponse:
    data: list[_FakeEmbeddingItem]


class _FlakyEmbeddings:
    def __init__(self, fail_times: int) -> None:
        self.fail_times = fail_times
        self.attempts = 0

    def create(self, **kwargs: Any) -> _FakeEmbeddingResponse:
        self.attempts += 1
        if self.attempts <= self.fail_times:
            raise TimeoutError("simulated timeout")
        inputs = kwargs["input"]
        if isinstance(inputs, str):
            inputs = [inputs]
        return _FakeEmbeddingResponse(
            data=[_FakeEmbeddingItem(index=i, embedding=[0.1] * 1024) for i, _ in enumerate(inputs)]
        )


class _RateLimitEmbeddings:
    def __init__(self) -> None:
        self.attempts = 0

    def create(self, **kwargs: Any) -> _FakeEmbeddingResponse:
        self.attempts += 1
        if self.attempts == 1:
            exc = type("RateLimitError", (Exception,), {"status_code": 429})()
            raise exc
        inputs = kwargs["input"]
        if isinstance(inputs, str):
            inputs = [inputs]
        return _FakeEmbeddingResponse(data=[_FakeEmbeddingItem(index=0, embedding=[0.1] * 1024)])


class _FakeOpenAIClient:
    def __init__(self, embeddings: Any) -> None:
        self.embeddings = embeddings


def test_invoke_with_retry_sync_recovers_from_timeout() -> None:
    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 2:
            raise TimeoutError("timeout")
        return "ok"

    assert invoke_with_retry_sync(flaky, max_retries=3) == "ok"
    assert calls["n"] == 2


def test_invoke_with_retry_sync_exhausts() -> None:
    def always_fail() -> str:
        raise TimeoutError("timeout")

    with pytest.raises(TimeoutError):
        invoke_with_retry_sync(always_fail, max_retries=2)


def test_dashscope_create_embeddings_retries_on_timeout() -> None:
    flaky = _FlakyEmbeddings(fail_times=2)
    client = _FakeOpenAIClient(flaky)
    backend = DashScopeEmbeddingBackend(api_key="sk-test", client=client)
    start = time.monotonic()
    vector = backend.encode_query("q")
    elapsed = time.monotonic() - start
    assert len(vector) == 1024
    assert flaky.attempts == 3
    assert elapsed >= 0.5


def test_dashscope_retries_on_rate_limit_status() -> None:
    client = _FakeOpenAIClient(_RateLimitEmbeddings())
    backend = DashScopeEmbeddingBackend(api_key="sk-test", client=client)
    vector = backend.encode_query("q")
    assert len(vector) == 1024


@pytest.mark.asyncio
async def test_ingestion_uses_embedding_batches() -> None:
    embedder = _CountingFakeEmbedder()
    segments = [ParsedSegment(text=f"段{i}。" * 40, position_meta={"i": i}) for i in range(50)]
    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(segments=segments),
        embedder=embedder,
        vector_store=_FakeVectorStore(),
        document_repo=_MemoryDocumentRepository(),
        file_store=_FakeFileStore(),
        chunk_size=64,
        chunk_overlap=0,
        embedding_batch_size=16,
    )
    result = await orchestrator.ingest(
        IngestFile(content=b"x" * 10, filename="doc.txt"),
    )
    assert result.status == "indexed"
    assert result.chunk_count > 0
    assert len(embedder.call_sizes) == (result.chunk_count + 15) // 16
    assert all(size <= 16 for size in embedder.call_sizes)
    assert sum(embedder.call_sizes) == result.chunk_count


def test_dashscope_non_retryable_maps_to_external_service_error() -> None:
    class _AuthFailEmbeddings:
        def create(self, **_kwargs: Any) -> _FakeEmbeddingResponse:
            raise ValueError("invalid key")

    client = _FakeOpenAIClient(_AuthFailEmbeddings())
    backend = DashScopeEmbeddingBackend(api_key="sk-test", client=client)
    with pytest.raises(ExternalServiceError):
        backend.encode_query("q")
