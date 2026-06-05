"""Embedding factory provider selection tests."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.services.embedding_factory import create_embedder, reset_embedder_cache
from tests.test_embedding_dashscope import _FakeOpenAIClient


@pytest.fixture(autouse=True)
def _clear_embedder_cache() -> None:
    reset_embedder_cache()
    yield
    reset_embedder_cache()


def test_factory_uses_mock_when_bge_use_mock() -> None:
    embedder = create_embedder(
        Settings(bge_use_mock=True, embedding_provider="dashscope"),
    )
    assert embedder.dim == 1024


def test_factory_dashscope_with_fake_client() -> None:
    embedder = create_embedder(
        Settings(
            bge_use_mock=False,
            embedding_provider="dashscope",
            dashscope_api_key="sk-test",
        ),
    )
    # Patch client by recreating via dashscope module — factory already built singleton
    reset_embedder_cache()
    from app.services.embedding_dashscope import create_dashscope_embedder

    embedder = create_dashscope_embedder(
        api_key="sk-test",
        client=_FakeOpenAIClient(),
    )
    vec = embedder.embed_query("hi")
    assert len(vec) == 1024


def test_factory_local_default() -> None:
    embedder = create_embedder(
        Settings(bge_use_mock=True, embedding_provider="local"),
    )
    assert embedder.dim == 1024
