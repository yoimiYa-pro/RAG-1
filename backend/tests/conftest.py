"""Pytest fixtures."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Generator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from qdrant_client import QdrantClient

# Must be set before ``app.main`` import (module-level ``get_settings()``).
os.environ.setdefault("BGE_USE_MOCK", "true")
os.environ.setdefault("QDRANT_URL", ":memory:")

from app.config import reset_settings
from app.dependencies import reset_container
from app.main import app
from app.services.vector_qdrant import QdrantVectorStore
from tests.fakes import FakeLLM

_DEFAULT_QDRANT_SERVICE_URL = "http://localhost:6333"


@pytest.fixture(autouse=True)
def _reset_di_container(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    """Isolate tests by resetting the DI container and using in-memory Qdrant."""
    monkeypatch.setenv("QDRANT_URL", ":memory:")
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    reset_settings()
    reset_container()
    yield
    reset_container()


@pytest.fixture
def qdrant_memory() -> QdrantVectorStore:
    """In-process Qdrant (``:memory:``), no Docker required."""
    return QdrantVectorStore(url=":memory:")


@pytest.fixture
def qdrant_service() -> QdrantVectorStore:
    """Real Qdrant at ``QDRANT_URL`` or ``http://localhost:6333``; skip if unreachable."""
    url = os.environ.get("QDRANT_URL", _DEFAULT_QDRANT_SERVICE_URL)
    if url == ":memory:":
        url = _DEFAULT_QDRANT_SERVICE_URL
    try:
        client = QdrantClient(url=url)
        client.get_collections()
    except Exception as exc:
        pytest.skip(f"Qdrant not available at {url}: {exc}")
    return QdrantVectorStore(url=url)


@pytest.fixture
def fake_llm() -> FakeLLM:
    """``ILLMClient`` double with fixed token stream (default tokens: 答, 案)."""
    return FakeLLM()


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """Async HTTP client for FastAPI app."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
