"""IM19: upload size / MIME validation (offline, httpx + fakes)."""

from __future__ import annotations

from collections.abc import Generator
from io import BytesIO

import pytest
from fastapi import UploadFile
from httpx import AsyncClient

from app.api.deps import get_ingestion, get_upload_guard
from app.api.upload_guard import read_with_limit, validate_upload_mime
from app.config import Settings, default_allowed_upload_mime, reset_settings
from app.exceptions import PayloadTooLargeError, UnsupportedMediaTypeError
from app.main import app
from app.services.upload_guard import ConfiguredUploadGuard, create_upload_guard
from tests.test_m2_api import _FakeIngestion


class _TinyUploadGuard:
    """Fake guard with a 4-byte cap for API tests."""

    def __init__(self) -> None:
        self._allowed = default_allowed_upload_mime()

    async def read_upload(self, file: UploadFile) -> bytes:
        validate_upload_mime(file.content_type, self._allowed)
        return await read_with_limit(file, max_bytes=4)


@pytest.fixture
def upload_guard_overrides() -> Generator[_FakeIngestion, None, None]:
    fake_ingestion = _FakeIngestion()
    app.dependency_overrides[get_ingestion] = lambda: fake_ingestion
    app.dependency_overrides[get_upload_guard] = lambda: _TinyUploadGuard()
    yield fake_ingestion
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_upload_rejects_oversized_payload(
    client: AsyncClient,
    upload_guard_overrides: _FakeIngestion,
) -> None:
    response = await client.post(
        "/api/documents",
        files={"file": ("big.txt", b"12345", "text/plain")},
    )
    assert response.status_code == 413
    body = response.json()
    assert body["code"] == "payload_too_large"
    assert len(upload_guard_overrides.ingested) == 0


@pytest.mark.asyncio
async def test_upload_rejects_disallowed_mime(
    client: AsyncClient,
    upload_guard_overrides: _FakeIngestion,
) -> None:
    response = await client.post(
        "/api/documents",
        files={"file": ("photo.png", b"png", "image/png")},
    )
    assert response.status_code == 415
    body = response.json()
    assert body["code"] == "unsupported_media_type"
    assert len(upload_guard_overrides.ingested) == 0


@pytest.mark.asyncio
async def test_upload_accepts_valid_file(
    client: AsyncClient,
    upload_guard_overrides: _FakeIngestion,
) -> None:
    response = await client.post(
        "/api/documents",
        files={"file": ("ok.txt", b"hi", "text/plain")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["document_id"] == "doc-fake-1"
    assert len(upload_guard_overrides.ingested) == 1
    assert upload_guard_overrides.ingested[0].content == b"hi"


@pytest.mark.asyncio
async def test_read_with_limit_raises_when_exceeded() -> None:
    upload = UploadFile(file=BytesIO(b"abcdef"), filename="a.txt")
    with pytest.raises(PayloadTooLargeError) as exc_info:
        await read_with_limit(upload, max_bytes=3)
    assert exc_info.value.code == "payload_too_large"


def test_validate_upload_mime_rejects_unknown() -> None:
    with pytest.raises(UnsupportedMediaTypeError) as exc_info:
        validate_upload_mime("image/png", default_allowed_upload_mime())
    assert exc_info.value.code == "unsupported_media_type"


def test_validate_upload_mime_allows_charset_suffix() -> None:
    validate_upload_mime("text/plain; charset=utf-8", default_allowed_upload_mime())


def test_validate_upload_mime_skips_missing_content_type() -> None:
    validate_upload_mime(None, default_allowed_upload_mime())


def test_create_upload_guard_respects_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "2")
    reset_settings()
    guard = create_upload_guard()
    assert isinstance(guard, ConfiguredUploadGuard)
    assert guard._max_bytes == 2 * 1024 * 1024


def test_settings_parse_allowed_upload_mime_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_UPLOAD_MIME", "text/plain,application/pdf")
    reset_settings()
    settings = Settings()
    assert settings.allowed_upload_mime == frozenset({"text/plain", "application/pdf"})
