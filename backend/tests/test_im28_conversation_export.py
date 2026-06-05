"""IM28: Conversation export to Markdown (offline)."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import reset_settings
from app.main import app
from app.orchestrators.conversation import ConversationManager
from app.schemas.types import MessageRecord, SessionMeta
from app.services.conversation_export import build_session_markdown, export_filename
from tests.test_m2_api import _FakeSessionRepo

pytest_plugins = ["tests.test_m2_api"]


@pytest.fixture
def export_client(
    api_overrides,
) -> Generator[tuple[AsyncClient, str], None, None]:
    _ingestion, _docs, conversation, _rag = api_overrides
    assert isinstance(conversation, ConversationManager)
    repo: _FakeSessionRepo = conversation._repo  # type: ignore[attr-defined]
    session_id = repo.create_session("导出测试")
    now = datetime.now(UTC)
    repo.add_message(
        session_id,
        MessageRecord(
            id="msg-1",
            session_id=session_id,
            role="user",
            content="什么是 RAG？",
            created_at=now,
        ),
    )
    repo.add_message(
        session_id,
        MessageRecord(
            id="msg-2",
            session_id=session_id,
            role="assistant",
            content="RAG 是检索增强生成。[1]",
            citations=[
                {
                    "index": 1,
                    "document_id": "doc-1",
                    "filename": "手册.pdf",
                    "position_meta": {"page": 3},
                    "snippet": "检索增强生成的定义…",
                    "cited": True,
                },
                {
                    "index": 2,
                    "document_id": "doc-2",
                    "filename": "笔记.md",
                    "position_meta": {},
                    "snippet": "未引用片段",
                    "cited": False,
                },
            ],
            created_at=now,
        ),
    )
    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")
    yield client, session_id
    app.dependency_overrides.clear()


def test_build_session_markdown_includes_messages_and_citations() -> None:
    session = SessionMeta(id="sess-1", title="测试会话")
    messages = [
        MessageRecord(
            id="m1",
            session_id="sess-1",
            role="user",
            content="你好",
        ),
        MessageRecord(
            id="m2",
            session_id="sess-1",
            role="assistant",
            content="你好！",
            citations=[
                {
                    "index": 1,
                    "document_id": "d1",
                    "filename": "a.pdf",
                    "position_meta": {"page": 2},
                    "snippet": "片段内容",
                    "cited": True,
                },
            ],
        ),
    ]
    md = build_session_markdown(session=session, messages=messages)
    assert "# 测试会话" in md
    assert "sess-1" in md
    assert "## 用户" in md
    assert "你好" in md
    assert "## 助手" in md
    assert "### 引用" in md
    assert "[1]" in md
    assert "a.pdf" in md
    assert "第2页" in md
    assert "片段内容" in md
    assert "已在回答中引用：是" in md


def test_export_filename_sanitizes_title() -> None:
    session = SessionMeta(id="id-1", title='报告/2026 "v1"')
    assert export_filename(session) == "报告_2026__v1_.md"


@pytest.mark.asyncio
async def test_feature_flags_default_export_off(
    export_client: tuple[AsyncClient, str],
) -> None:
    client, _ = export_client
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    assert response.json()["conversation_export_enabled"] is False


@pytest.mark.asyncio
async def test_export_endpoint_disabled_by_default(
    export_client: tuple[AsyncClient, str],
) -> None:
    client, session_id = export_client
    response = await client.get(f"/api/sessions/{session_id}/export", params={"format": "md"})
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_export_endpoint_returns_markdown_when_enabled(
    export_client: tuple[AsyncClient, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_id = export_client
    monkeypatch.setenv("CONVERSATION_EXPORT_ENABLED", "true")
    reset_settings()

    response = await client.get(f"/api/sessions/{session_id}/export", params={"format": "md"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    disposition = response.headers.get("content-disposition", "")
    assert ".md" in disposition.lower()

    body = response.text
    assert "什么是 RAG？" in body
    assert "RAG 是检索增强生成" in body
    assert "### 引用" in body
    assert "手册.pdf" in body
    assert "第3页" in body
    assert "检索增强生成的定义" in body
    assert "已在回答中引用：是" in body
    assert "已在回答中引用：否" in body


@pytest.mark.asyncio
async def test_export_unsupported_format_returns_400(
    export_client: tuple[AsyncClient, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_id = export_client
    monkeypatch.setenv("CONVERSATION_EXPORT_ENABLED", "true")
    reset_settings()

    response = await client.get(
        f"/api/sessions/{session_id}/export",
        params={"format": "pdf"},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_export_missing_session_returns_404(
    export_client: tuple[AsyncClient, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = export_client
    monkeypatch.setenv("CONVERSATION_EXPORT_ENABLED", "true")
    reset_settings()

    response = await client.get(
        "/api/sessions/nonexistent-session/export",
        params={"format": "md"},
    )
    assert response.status_code == 404
