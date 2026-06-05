"""IM22 URL / web page import tests (offline fakes, no network)."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

from app.config import Settings, reset_settings
from app.exceptions import (
    ExternalServiceError,
    NotFoundError,
    PayloadTooLargeError,
    ValidationAppError,
)
from app.interfaces.url_fetcher import UrlFetchResult
from app.interfaces.web_extractor import WebExtractResult
from app.orchestrators.ingestion import create_ingestion_orchestrator
from app.schemas.types import ChunkRecord, DocumentMeta, ParsedSegment, VectorPoint
from app.services.url_fetch import HttpUrlFetcher, decode_response_body
from app.services.url_import_utils import (
    build_url_import_text,
    compute_url_hash,
    normalize_url,
    url_to_filename,
    validate_url_for_fetch,
)
from app.services.web_extract import HtmlWebContentExtractor, extract_main_text_from_html

SAMPLE_HTML = """
<!DOCTYPE html>
<html>
<head><title>示例文章标题</title><meta charset="utf-8"></head>
<body>
<nav>导航菜单应被忽略</nav>
<article>
  <h1>正文标题</h1>
  <p>这是网页正文第一段，包含足够的中文内容用于分块测试。</p>
  <p>第二段正文继续描述产品功能与使用说明。</p>
</article>
<footer>页脚广告</footer>
</body>
</html>
"""


class _FakeUrlFetcher:
    def __init__(
        self, html: str = SAMPLE_HTML, final_url: str = "https://example.com/article"
    ) -> None:
        self.fetched_urls: list[str] = []
        self._html = html
        self._final_url = final_url

    def fetch(self, url: str) -> UrlFetchResult:
        self.fetched_urls.append(url)
        return UrlFetchResult(html=self._html, final_url=self._final_url)


class _FakeWebExtractor:
    def __init__(self, text: str = "示例正文", title: str | None = "示例文章标题") -> None:
        self._text = text
        self._title = title

    def extract(self, html: str, *, page_url: str | None = None) -> WebExtractResult:
        del html, page_url
        return WebExtractResult(text=self._text, title=self._title)


class _MemoryDocumentRepository:
    def __init__(self) -> None:
        self._documents: dict[str, DocumentMeta] = {}
        self._chunks: dict[str, list[ChunkRecord]] = {}

    def create_document(self, meta: DocumentMeta) -> str:
        self._documents[meta.id] = meta
        self._chunks.setdefault(meta.id, [])
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        self._documents[document_id].chunk_count = len(chunks)
        self._chunks[document_id] = chunks

    def get_chunk(self, chunk_id: str) -> ChunkRecord | None:
        for chunks in self._chunks.values():
            for chunk in chunks:
                if chunk.id == chunk_id:
                    return chunk
        return None

    def list_documents(self) -> list[DocumentMeta]:
        return list(self._documents.values())

    def get_document(self, document_id: str) -> DocumentMeta | None:
        return self._documents.get(document_id)

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        for doc in self._documents.values():
            if doc.file_hash == file_hash:
                return doc
        return None

    def update_document(self, meta: DocumentMeta) -> None:
        self._documents[meta.id] = meta

    def clear_chunks(self, document_id: str) -> None:
        self._chunks[document_id] = []

    def delete_document(self, document_id: str) -> None:
        self._documents.pop(document_id, None)
        self._chunks.pop(document_id, None)


class _FakeFileStore:
    def save(self, content: bytes, filename: str, document_id: str) -> str:
        return f"/fake/{document_id}/{filename}"

    def get_path(self, document_id: str) -> str:
        return f"/fake/{document_id}/file.txt"

    def delete(self, document_id: str) -> None:
        pass


class _FakeParser:
    def supports(self, filename: str) -> bool:
        return filename.endswith(".txt")

    def parse(self, file_path: str) -> list[ParsedSegment]:
        del file_path
        return [
            ParsedSegment(
                text="示例正文段落。" * 40,
                position_meta={"paragraph": 0},
            ),
        ]


class _FakeEmbedder:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        del text
        return [0.1, 0.2, 0.3]


class _FakeVectorStore:
    def __init__(self) -> None:
        self.points: list[VectorPoint] = []

    def upsert(self, points: list[VectorPoint]) -> None:
        self.points.extend(points)

    def delete_by_document(self, document_id: str) -> None:
        self.points = [p for p in self.points if p.payload.get("document_id") != document_id]

    def update_payload_by_document(self, document_id: str, payload: dict[str, Any]) -> None:
        del document_id, payload


def test_normalize_url_strips_fragment() -> None:
    assert normalize_url("https://Example.com/path#section") == "https://example.com/path"


def test_normalize_url_rejects_empty() -> None:
    with pytest.raises(ValidationAppError):
        normalize_url("   ")


def test_validate_url_rejects_ftp() -> None:
    with pytest.raises(ValidationAppError):
        validate_url_for_fetch("ftp://example.com/file")


def test_decode_response_body_uses_charset_header() -> None:
    text = decode_response_body("中文".encode("gbk"), content_type="text/html; charset=gbk")
    assert text == "中文"


def test_decode_response_body_meta_charset_fallback() -> None:
    html = b'<meta charset="gbk">' + "测试".encode("gbk")
    text = decode_response_body(html, html_snippet=html)
    assert "测试" in text


def test_url_to_filename_sanitizes() -> None:
    name = url_to_filename("标题<>", "https://example.com/a/b")
    assert name.endswith(".txt")
    assert "<" not in name


def test_http_url_fetcher_success(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeResponse:
        status_code = 200
        content = b"<html><body><p>fetched</p></body></html>"
        headers = {"content-type": "text/html; charset=utf-8"}

        @property
        def url(self) -> str:
            return "https://example.com/page"

    class _FakeClient:
        def __init__(self, **kwargs: object) -> None:
            del kwargs

        def __enter__(self) -> _FakeClient:
            return self

        def __exit__(self, *args: object) -> None:
            del args

        def get(self, url: str) -> _FakeResponse:
            del url
            return _FakeResponse()

    monkeypatch.setattr("app.services.url_fetch.httpx.Client", _FakeClient)
    result = HttpUrlFetcher(timeout_sec=5.0, max_response_bytes=10_000).fetch(
        "https://example.com/page",
    )
    assert "fetched" in result.html
    assert result.final_url == "https://example.com/page"


def test_http_url_fetcher_rejects_oversized(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeResponse:
        status_code = 200
        content = b"x" * 20
        headers = {"content-type": "text/html"}

        @property
        def url(self) -> str:
            return "https://example.com/big"

    class _FakeClient:
        def __init__(self, **kwargs: object) -> None:
            del kwargs

        def __enter__(self) -> _FakeClient:
            return self

        def __exit__(self, *args: object) -> None:
            del args

        def get(self, url: str) -> _FakeResponse:
            del url
            return _FakeResponse()

    monkeypatch.setattr("app.services.url_fetch.httpx.Client", _FakeClient)
    with pytest.raises(PayloadTooLargeError):
        HttpUrlFetcher(max_response_bytes=10).fetch("https://example.com/big")


def test_http_url_fetcher_rejects_non_html(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeResponse:
        status_code = 200
        content = b"binary"
        headers = {"content-type": "application/pdf"}

        @property
        def url(self) -> str:
            return "https://example.com/file.pdf"

    class _FakeClient:
        def __init__(self, **kwargs: object) -> None:
            del kwargs

        def __enter__(self) -> _FakeClient:
            return self

        def __exit__(self, *args: object) -> None:
            del args

        def get(self, url: str) -> _FakeResponse:
            del url
            return _FakeResponse()

    monkeypatch.setattr("app.services.url_fetch.httpx.Client", _FakeClient)
    with pytest.raises(ValidationAppError):
        HttpUrlFetcher().fetch("https://example.com/file.pdf")


def test_http_url_fetcher_http_error_status(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeResponse:
        status_code = 500
        content = b"err"
        headers = {"content-type": "text/html"}

        @property
        def url(self) -> str:
            return "https://example.com/err"

    class _FakeClient:
        def __init__(self, **kwargs: object) -> None:
            del kwargs

        def __enter__(self) -> _FakeClient:
            return self

        def __exit__(self, *args: object) -> None:
            del args

        def get(self, url: str) -> _FakeResponse:
            del url
            return _FakeResponse()

    monkeypatch.setattr("app.services.url_fetch.httpx.Client", _FakeClient)
    with pytest.raises(ExternalServiceError):
        HttpUrlFetcher().fetch("https://example.com/err")


def test_html_extractor_skips_nav_and_keeps_article() -> None:
    text, title = extract_main_text_from_html(SAMPLE_HTML)
    assert title == "示例文章标题"
    assert "导航菜单" not in text
    assert "正文第一段" in text
    assert "页脚广告" not in text


def test_build_url_import_text_includes_source() -> None:
    body = build_url_import_text("hello", source_url="https://a.com", title="T")
    assert "# Source: https://a.com" in body
    assert "# Title: T" in body
    assert "hello" in body


@pytest.mark.asyncio
async def test_ingest_url_missing_components_raises() -> None:
    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=_MemoryDocumentRepository(),
        file_store=_FakeFileStore(),
        url_import_enabled=True,
        url_fetcher=None,
        web_extractor=None,
    )
    with pytest.raises(ExternalServiceError):
        await orchestrator.ingest_url("https://example.com/page")


@pytest.mark.asyncio
async def test_ingest_url_disabled_raises_not_found() -> None:
    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=_MemoryDocumentRepository(),
        file_store=_FakeFileStore(),
        url_import_enabled=False,
        url_fetcher=_FakeUrlFetcher(),
        web_extractor=_FakeWebExtractor(),
    )
    with pytest.raises(NotFoundError):
        await orchestrator.ingest_url("https://example.com/page")


@pytest.mark.asyncio
async def test_ingest_url_fake_fetcher_indexes_document() -> None:
    repo = _MemoryDocumentRepository()
    fetcher = _FakeUrlFetcher()
    extractor = HtmlWebContentExtractor()
    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=repo,
        file_store=_FakeFileStore(),
        url_import_enabled=True,
        url_fetcher=fetcher,
        web_extractor=extractor,
    )
    result = await orchestrator.ingest_url("https://example.com/article#frag")
    assert result.status == "indexed"
    assert result.chunk_count >= 1
    assert fetcher.fetched_urls == ["https://example.com/article"]
    doc = repo.get_document(result.document_id)
    assert doc is not None
    assert doc.file_hash == compute_url_hash("https://example.com/article")
    assert doc.filename.endswith(".txt")


@pytest.mark.asyncio
async def test_ingest_url_skips_duplicate_url_hash() -> None:
    repo = _MemoryDocumentRepository()
    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=repo,
        file_store=_FakeFileStore(),
        url_import_enabled=True,
        url_fetcher=_FakeUrlFetcher(),
        web_extractor=_FakeWebExtractor(),
    )
    first = await orchestrator.ingest_url("https://example.com/dup")
    second = await orchestrator.ingest_url("https://example.com/dup")
    assert first.skipped is False
    assert second.skipped is True
    assert second.document_id == first.document_id


@pytest.mark.asyncio
async def test_ingest_url_empty_body_raises_validation() -> None:
    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=_MemoryDocumentRepository(),
        file_store=_FakeFileStore(),
        url_import_enabled=True,
        url_fetcher=_FakeUrlFetcher(),
        web_extractor=_FakeWebExtractor(text="   "),
    )
    with pytest.raises(ValidationAppError):
        await orchestrator.ingest_url("https://example.com/empty")


@pytest.mark.asyncio
async def test_import_url_api_disabled_returns_404(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/documents/import-url",
        json={"url": "https://example.com/page"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_import_url_api_when_enabled(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api.deps import get_document_repo, get_ingestion
    from app.config import get_settings
    from app.main import app

    monkeypatch.setenv("URL_IMPORT_ENABLED", "true")
    reset_settings()
    get_settings()

    repo = _MemoryDocumentRepository()
    orchestrator = create_ingestion_orchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=repo,
        file_store=_FakeFileStore(),
        url_import_enabled=True,
        url_fetcher=_FakeUrlFetcher(),
        web_extractor=HtmlWebContentExtractor(),
    )
    app.dependency_overrides[get_ingestion] = lambda: orchestrator
    app.dependency_overrides[get_document_repo] = lambda: repo
    try:
        resp = await client.post(
            "/api/documents/import-url",
            json={"url": "https://example.com/api-article"},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "indexed"
        assert body["chunk_count"] >= 1
        assert body["filename"].endswith(".txt")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_features_endpoint_includes_url_import(client: AsyncClient) -> None:
    resp = await client.get("/api/config/features")
    assert resp.status_code == 200
    body = resp.json()
    assert "url_import_enabled" in body
    assert body["url_import_enabled"] is False


def test_settings_url_import_default_off() -> None:
    settings = Settings()
    assert settings.url_import_enabled is False
