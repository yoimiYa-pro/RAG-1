"""Configured upload guard (IM19)."""

from __future__ import annotations

from fastapi import UploadFile

from app.api.upload_guard import read_with_limit, validate_upload_mime
from app.config import Settings, effective_allowed_upload_mime, get_settings


class ConfiguredUploadGuard:
    """IUploadGuard implementation driven by application settings."""

    def __init__(self, *, max_bytes: int, allowed_mime: frozenset[str]) -> None:
        self._max_bytes = max_bytes
        self._allowed_mime = allowed_mime

    async def read_upload(self, file: UploadFile) -> bytes:
        validate_upload_mime(file.content_type, self._allowed_mime)
        return await read_with_limit(file, self._max_bytes)


def create_upload_guard(settings: Settings | None = None) -> ConfiguredUploadGuard:
    """Build upload guard from settings (or cached singleton settings)."""
    cfg = settings or get_settings()
    max_bytes = cfg.max_upload_size_mb * 1024 * 1024
    return ConfiguredUploadGuard(
        max_bytes=max_bytes,
        allowed_mime=effective_allowed_upload_mime(cfg),
    )
