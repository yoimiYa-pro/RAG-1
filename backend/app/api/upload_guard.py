"""Upload MIME whitelist and streaming size limit (IM19)."""

from __future__ import annotations

from fastapi import UploadFile

from app.exceptions import PayloadTooLargeError, UnsupportedMediaTypeError

_CHUNK_SIZE = 1 << 20  # 1 MiB per read


def normalize_mime(content_type: str) -> str:
    """Strip parameters (e.g. charset) and lowercase the primary MIME type."""
    return content_type.split(";", maxsplit=1)[0].strip().lower()


def validate_upload_mime(
    content_type: str | None,
    allowed: frozenset[str],
) -> None:
    """Reject disallowed MIME types; skip check when Content-Type is absent."""
    if not content_type:
        return
    mime = normalize_mime(content_type)
    if mime not in allowed:
        raise UnsupportedMediaTypeError(
            detail=f"content_type={content_type!r} not in allowed set",
        )


async def read_with_limit(file: UploadFile, max_bytes: int) -> bytes:
    """Read upload in chunks; raise PayloadTooLargeError when total exceeds max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while data := await file.read(_CHUNK_SIZE):
        total += len(data)
        if total > max_bytes:
            raise PayloadTooLargeError(detail=f">{max_bytes} bytes")
        chunks.append(data)
    return b"".join(chunks)
