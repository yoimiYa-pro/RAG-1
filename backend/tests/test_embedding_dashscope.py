"""DashScope cloud embedding backend tests."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from app.exceptions import ValidationAppError
from app.services.embedding_dashscope import (
    DashScopeEmbeddingBackend,
    create_dashscope_embedder,
)


@dataclass
class _FakeEmbeddingItem:
    index: int
    embedding: list[float]


@dataclass
class _FakeEmbeddingResponse:
    data: list[_FakeEmbeddingItem]


class _FakeEmbeddings:
    def __init__(self) -> None:
        self.last_kwargs: dict[str, Any] | None = None

    def create(self, **kwargs: Any) -> _FakeEmbeddingResponse:
        self.last_kwargs = kwargs
        inputs = kwargs["input"]
        if isinstance(inputs, str):
            inputs = [inputs]
        return _FakeEmbeddingResponse(
            data=[_FakeEmbeddingItem(index=i, embedding=[0.1] * 1024) for i, _ in enumerate(inputs)]
        )


class _FakeOpenAIClient:
    def __init__(self) -> None:
        self.embeddings = _FakeEmbeddings()


def test_dashscope_requires_api_key() -> None:
    with pytest.raises(ValidationAppError):
        DashScopeEmbeddingBackend(api_key="", client=_FakeOpenAIClient())


def test_encode_query_uses_dimensions_1024() -> None:
    client = _FakeOpenAIClient()
    backend = DashScopeEmbeddingBackend(
        api_key="sk-test",
        client=client,
    )
    vector = backend.encode_query("测试问题")
    assert len(vector) == 1024
    assert client.embeddings.last_kwargs is not None
    assert client.embeddings.last_kwargs["dimensions"] == 1024
    assert client.embeddings.last_kwargs["model"] == "text-embedding-v4"


def test_encode_documents_batch() -> None:
    client = _FakeOpenAIClient()
    backend = DashScopeEmbeddingBackend(api_key="sk-test", client=client)
    vectors = backend.encode_documents(["a", "b"])
    assert len(vectors) == 2
    assert all(len(v) == 1024 for v in vectors)


def test_encode_documents_splits_batches_over_ten() -> None:
    client = _FakeOpenAIClient()
    backend = DashScopeEmbeddingBackend(api_key="sk-test", client=client)
    texts = [f"t{i}" for i in range(15)]
    vectors = backend.encode_documents(texts)
    assert len(vectors) == 15
    assert client.embeddings.last_kwargs is not None
    assert len(client.embeddings.last_kwargs["input"]) == 5


def test_create_dashscope_embedder_dim() -> None:
    embedder = create_dashscope_embedder(api_key="sk-test", client=_FakeOpenAIClient())
    assert embedder.dim == 1024
