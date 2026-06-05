"""IM17 request-scoped trace id (middleware, logging, SSE)."""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.api.trace import (
    REQUEST_ID_HEADER,
    TraceIdFilter,
    TraceMiddleware,
    trace_id_var,
)
from app.logging_conf import configure_logging
from app.main import app
from app.orchestrators.conversation import ConversationManager
from tests.test_m2_api import _FakeRagQa

pytest_plugins = ["tests.test_m2_api"]


@pytest_asyncio.fixture
async def trace_client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_health_response_includes_request_id(trace_client: AsyncClient) -> None:
    response = await trace_client.get("/health")
    assert response.status_code == 200
    rid = response.headers.get(REQUEST_ID_HEADER)
    assert rid is not None
    assert len(rid) == 12
    assert re.fullmatch(r"[0-9a-f]{12}", rid)


@pytest.mark.asyncio
async def test_custom_request_id_is_preserved(trace_client: AsyncClient) -> None:
    custom = "my-trace-abc123"
    response = await trace_client.get(
        "/health",
        headers={REQUEST_ID_HEADER: custom},
    )
    assert response.status_code == 200
    assert response.headers.get(REQUEST_ID_HEADER) == custom


def test_trace_id_filter_injects_context_value() -> None:
    filt = TraceIdFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello",
        args=(),
        exc_info=None,
    )
    token = trace_id_var.set("ctx-trace-99")
    try:
        assert filt.filter(record) is True
        assert record.trace_id == "ctx-trace-99"
    finally:
        trace_id_var.reset(token)


def test_trace_id_filter_default_outside_request() -> None:
    filt = TraceIdFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello",
        args=(),
        exc_info=None,
    )
    assert filt.filter(record) is True
    assert record.trace_id == "-"


def test_configure_logging_attaches_trace_id_filter() -> None:
    configure_logging("INFO")
    root = logging.getLogger()
    filters = [f for h in root.handlers for f in h.filters]
    assert any(isinstance(f, TraceIdFilter) for f in filters)


@pytest.mark.asyncio
async def test_chat_sse_includes_request_id_header(
    trace_client: AsyncClient,
    api_overrides: tuple[object, object, ConversationManager, _FakeRagQa],
) -> None:
    _, _, conversation, _ = api_overrides
    session_id = conversation.create_session(None)
    custom = "sse-trace-xyz"

    async with trace_client.stream(
        "POST",
        "/api/chat",
        json={"session_id": session_id, "question": "什么是 RAG？"},
        headers={REQUEST_ID_HEADER: custom},
    ) as response:
        assert response.status_code == 200
        assert response.headers.get(REQUEST_ID_HEADER) == custom
        await response.aread()


def test_trace_middleware_class_registered_on_app() -> None:
    assert any(m.cls is TraceMiddleware for m in app.user_middleware)
