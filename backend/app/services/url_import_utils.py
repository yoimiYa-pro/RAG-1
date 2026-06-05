"""URL normalization and validation helpers (IM22)."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse, urlunparse

from app.exceptions import ValidationAppError

_ALLOWED_SCHEMES = frozenset({"http", "https"})
_FILENAME_SAFE_RE = re.compile(r"[^\w\u4e00-\u9fff.-]+", re.UNICODE)
_MAX_FILENAME_LEN = 120


def normalize_url(url: str) -> str:
    """Strip whitespace and remove URL fragment."""
    stripped = url.strip()
    if not stripped:
        raise ValidationAppError(message="URL 不能为空")
    parsed = urlparse(stripped)
    if not parsed.scheme or not parsed.netloc:
        raise ValidationAppError(message="URL 格式无效，需包含协议与主机名")
    normalized = urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path or "/",
            parsed.params,
            parsed.query,
            "",
        ),
    )
    return normalized


def validate_url_for_fetch(url: str) -> None:
    """Ensure URL uses http(s) only."""
    parsed = urlparse(url)
    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise ValidationAppError(
            message="仅支持 http 或 https 链接",
            detail=parsed.scheme or "(无协议)",
        )


def compute_url_hash(url: str) -> str:
    """Return SHA-256 hex digest of normalized URL (dedup key for URL imports)."""
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def url_to_filename(title: str | None, url: str) -> str:
    """Build a safe .txt filename for stored URL content."""
    base = (title or "").strip()
    if not base:
        path = urlparse(url).path.rstrip("/")
        base = path.split("/")[-1] if path else urlparse(url).netloc
    safe = _FILENAME_SAFE_RE.sub("_", base).strip("._")
    if not safe:
        safe = "webpage"
    if len(safe) > _MAX_FILENAME_LEN:
        safe = safe[:_MAX_FILENAME_LEN]
    if not safe.endswith(".txt"):
        safe = f"{safe}.txt"
    return safe


def build_url_import_text(body: str, *, source_url: str, title: str | None) -> str:
    """Prefix stored file with source metadata for retrieval context."""
    header_lines = [f"# Source: {source_url}"]
    if title and title.strip():
        header_lines.append(f"# Title: {title.strip()}")
    header_lines.append("")
    return "\n".join(header_lines) + body.strip() + "\n"
