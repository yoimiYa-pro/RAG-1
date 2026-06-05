"""IM27: PDF source preview — raw document stream and feature flags (offline)."""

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
from app.services.document_raw import media_type_for_document, resolve_document_raw_path
from app.storage.file_store import LocalFileStore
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
def raw_pdf_file(tmp_path: Path) -> tuple[str, Path]:
    doc_id = "doc-pdf-1"
    pdf_path = tmp_path / f"{doc_id}.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")
    return doc_id, pdf_path


@pytest.fixture
def raw_client(
    raw_pdf_file: tuple[str, Path],
) -> Generator[tuple[AsyncClient, str, Path, _FakeDocumentRepo], None, None]:
    doc_id, pdf_path = raw_pdf_file
    fake_repo = _FakeDocumentRepo()
    fake_repo.create_document(
        DocumentMeta(
            id=doc_id,
            filename="手册.pdf",
            file_type="pdf",
            file_path=str(pdf_path),
            file_hash="hash-pdf",
            status="indexed",
            chunk_count=1,
        )
    )
    file_store = _FakeFileStore({doc_id: str(pdf_path)})
    app.dependency_overrides[get_document_repo] = lambda: fake_repo
    app.dependency_overrides[get_file_store] = lambda: file_store
    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")
    yield client, doc_id, pdf_path, fake_repo
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_feature_flags_default_off(
    raw_client: tuple[AsyncClient, str, Path, _FakeDocumentRepo],
) -> None:
    client, _, _, _ = raw_client
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    assert response.json() == {
        "pdf_source_preview_enabled": False,
        "multi_kb_enabled": False,
        "scoped_qa_enabled": False,
        "url_import_enabled": False,
        "folder_watch_enabled": False,
        "near_duplicate_detection_enabled": False,
        "conversation_export_enabled": False,
        "followup_suggestions_enabled": False,
        "voice_input_enabled": False,
        "tts_enabled": False,
        "knowledge_graph_enabled": False,
        "multimodal_enabled": False,
    }


@pytest.mark.asyncio
async def test_raw_endpoint_disabled_by_default(
    raw_client: tuple[AsyncClient, str, Path, _FakeDocumentRepo],
) -> None:
    client, doc_id, _, _ = raw_client
    response = await client.get(f"/api/documents/{doc_id}/raw")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_raw_endpoint_streams_pdf_when_enabled(
    raw_client: tuple[AsyncClient, str, Path, _FakeDocumentRepo],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, doc_id, pdf_path, _ = raw_client
    monkeypatch.setenv("PDF_SOURCE_PREVIEW_ENABLED", "true")
    reset_settings()

    response = await client.get(f"/api/documents/{doc_id}/raw")
    assert response.status_code == 200
    assert response.content == pdf_path.read_bytes()
    assert response.headers["content-type"].startswith("application/pdf")
    disposition = response.headers.get("content-disposition", "")
    assert "content-disposition" in response.headers
    assert "inline" in disposition.lower()
    assert ".pdf" in disposition.lower()


@pytest.mark.asyncio
async def test_raw_endpoint_missing_document_returns_404(
    raw_client: tuple[AsyncClient, str, Path, _FakeDocumentRepo],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, _, _ = raw_client
    monkeypatch.setenv("PDF_SOURCE_PREVIEW_ENABLED", "true")
    reset_settings()

    response = await client.get("/api/documents/missing/raw")
    assert response.status_code == 404


def test_media_type_for_document_pdf() -> None:
    doc = DocumentMeta(
        id="d",
        filename="a.pdf",
        file_type="pdf",
        file_path="/x",
        file_hash="h",
    )
    assert media_type_for_document(doc) == "application/pdf"


def test_resolve_document_raw_path_uses_file_store(tmp_path: Path) -> None:
    doc_id = "doc-resolve"
    pdf_path = tmp_path / f"{doc_id}.pdf"
    pdf_path.write_bytes(b"data")
    fake_repo = _FakeDocumentRepo()
    fake_repo.create_document(
        DocumentMeta(
            id=doc_id,
            filename="r.pdf",
            file_type="pdf",
            file_path=str(pdf_path),
            file_hash="h",
        )
    )
    store = LocalFileStore(tmp_path)
    store.save(b"data", "r.pdf", doc_id)
    doc, path = resolve_document_raw_path(
        doc_id,
        document_repo=fake_repo,
        file_store=store,
    )
    assert doc.id == doc_id
    assert path == pdf_path.resolve()
