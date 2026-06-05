"""End-to-end smoke tests with real or semi-real dependencies."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.config import reset_settings
from app.dependencies import reset_container
from app.main import app

pytestmark = pytest.mark.e2e


def _qdrant_on_localhost() -> bool:
    """Whether a real Qdrant instance is listening on the default port."""
    try:
        resp = httpx.get("http://127.0.0.1:6333/readyz", timeout=2.0)
        return resp.status_code == 200
    except Exception:
        return False


def _deepseek_configured() -> bool:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    return bool(key)


@pytest.fixture
def e2e_tmp_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolate sqlite/file store per test run."""
    data_dir = tmp_path / "e2e_data"
    data_dir.mkdir()
    monkeypatch.setenv("SQLITE_URL", f"sqlite:///{(data_dir / 'test.db').as_posix()}")
    monkeypatch.setenv("FILE_STORE_DIR", str(data_dir / "files"))
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    if _qdrant_on_localhost():
        monkeypatch.setenv("QDRANT_URL", "http://127.0.0.1:6333")
    else:
        monkeypatch.setenv("QDRANT_URL", ":memory:")
    reset_settings()
    reset_container()
    yield data_dir
    reset_container()
    reset_settings()


def _parse_sse_events(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_line = ""
        for line in block.split("\n"):
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_line = line[5:].strip()
        if data_line:
            events.append((event_name, json.loads(data_line)))
    return events


@pytest.mark.asyncio
async def test_e2e_upload_session_chat(e2e_tmp_dirs: Path) -> None:
    """Main flow: upload → list → session → chat SSE (mock BGE, Qdrant real or :memory:)."""
    sample = e2e_tmp_dirs / "sample.md"
    sample.write_text("# E2E\n\n这是端到端测试文档内容。", encoding="utf-8")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with sample.open("rb") as handle:
            upload = await client.post(
                "/api/documents",
                files={"file": ("sample.md", handle, "text/markdown")},
            )
        assert upload.status_code == 200, upload.text
        doc_id = upload.json()["document_id"]

        listed = await client.get("/api/documents")
        assert listed.status_code == 200
        assert any(d["document_id"] == doc_id for d in listed.json())

        session = await client.post("/api/sessions", json={"title": "E2E"})
        session_id = session.json()["session_id"]

        if not _deepseek_configured():
            pytest.skip("DEEPSEEK_API_KEY not set; chat step skipped (set in .env or env)")

        chat = await client.post(
            "/api/chat",
            json={"session_id": session_id, "question": "文档讲了什么？"},
        )
        assert chat.status_code == 200
        events = _parse_sse_events(chat.text)
        event_types = [name for name, _ in events]
        assert "token" in event_types or "error" in event_types
        if "error" not in event_types:
            assert "done" in event_types
            token_payload = next(data for name, data in events if name == "token")
            assert token_payload.get("delta")


@pytest.mark.asyncio
async def test_e2e_summarize_after_upload(e2e_tmp_dirs: Path) -> None:
    """Upload a document then stream summary via POST /api/summarize."""
    sample = e2e_tmp_dirs / "summary.md"
    sample.write_text("# 总结测试\n\n项目目标与里程碑说明。", encoding="utf-8")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with sample.open("rb") as handle:
            upload = await client.post(
                "/api/documents",
                files={"file": ("summary.md", handle, "text/markdown")},
            )
        assert upload.status_code == 200, upload.text
        doc_id = upload.json()["document_id"]

        if not _deepseek_configured():
            pytest.skip("DEEPSEEK_API_KEY not set; summarize step skipped (set in .env or env)")

        summarize = await client.post(
            "/api/summarize",
            json={"document_id": doc_id},
        )
        assert summarize.status_code == 200
        events = _parse_sse_events(summarize.text)
        event_types = [name for name, _ in events]
        assert "token" in event_types or "error" in event_types
        if "error" not in event_types:
            assert "done" in event_types


@pytest.mark.asyncio
async def test_e2e_search_after_upload(e2e_tmp_dirs: Path) -> None:
    content = f"唯一标记 {uuid.uuid4().hex}"
    md = e2e_tmp_dirs / "findme.md"
    md.write_text(content, encoding="utf-8")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with md.open("rb") as handle:
            await client.post(
                "/api/documents",
                files={"file": ("findme.md", handle, "text/markdown")},
            )
        search = await client.post("/api/search", json={"query": content[:16]})
        assert search.status_code == 200
        fragments = search.json()["fragments"]
        assert isinstance(fragments, list)
