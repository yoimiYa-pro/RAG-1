"""IM27 extension: text source preview for non-PDF documents."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_document_repo, get_file_store
from app.config import reset_settings
from app.exceptions import NotFoundError
from app.main import app
from app.schemas.types import DocumentMeta
from app.schemas.types import ParsedSegment
from app.services.document_text_preview import segments_to_preview_content
from tests.test_m2_api import _FakeDocumentRepo

pytest_plugins = ["tests.test_m2_api"]


class _FakeFileStore:
    def __init__(self, paths: dict[str, str]) -> None:
        self._paths = paths

    def save(self, content: bytes, filename: str, document_id: str) -> str:
        return self._paths[document_id]

    def get_path(self, document_id: str) -> str:
        if document_id not in self._paths:
            raise NotFoundError(message="文件不存在", detail=f"document_id={document_id}")
        return self._paths[document_id]

    def delete(self, document_id: str) -> None:
        self._paths.pop(document_id, None)


@pytest.fixture
def text_client(tmp_path: Path) -> Generator[tuple[AsyncClient, str, Path], None, None]:
    doc_id = "doc-md-1"
    md_path = tmp_path / f"{doc_id}.md"
    md_path.write_text("# 标题\n\n这是引用片段内容。\n", encoding="utf-8")
    fake_repo = _FakeDocumentRepo()
    fake_repo.create_document(
        DocumentMeta(
            id=doc_id,
            filename="笔记.md",
            file_type="md",
            file_path=str(md_path),
            file_hash="hash-md",
            status="indexed",
            chunk_count=1,
        )
    )
    file_store = _FakeFileStore({doc_id: str(md_path)})
    app.dependency_overrides[get_document_repo] = lambda: fake_repo
    app.dependency_overrides[get_file_store] = lambda: file_store
    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")
    yield client, doc_id, md_path
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_text_preview_disabled_by_default(
    text_client: tuple[AsyncClient, str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, doc_id, _ = text_client
    monkeypatch.setenv("PDF_SOURCE_PREVIEW_ENABLED", "false")
    reset_settings()
    response = await client.get(f"/api/documents/{doc_id}/text")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_text_preview_returns_markdown_content(
    text_client: tuple[AsyncClient, str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, doc_id, md_path = text_client
    monkeypatch.setenv("PDF_SOURCE_PREVIEW_ENABLED", "true")
    reset_settings()

    response = await client.get(f"/api/documents/{doc_id}/text")
    assert response.status_code == 200
    payload = response.json()
    assert payload["document_id"] == doc_id
    assert payload["filename"] == "笔记.md"
    assert payload["content"] == md_path.read_text(encoding="utf-8")


def test_segments_to_preview_content_adds_position_labels() -> None:
    content = segments_to_preview_content(
        [
            ParsedSegment(text="第一段", position_meta={"paragraph": 0}),
            ParsedSegment(text="第二段", position_meta={"slide": 2}),
        ],
    )
    assert "【段落0】" in content
    assert "【幻灯片2】" in content
    assert "第一段" in content
