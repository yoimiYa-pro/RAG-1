"""HTTP URL fetcher for web import (IM22)."""

from __future__ import annotations

import re

import httpx

from app.config import Settings, get_settings
from app.exceptions import ExternalServiceError, PayloadTooLargeError, ValidationAppError
from app.interfaces.url_fetcher import IUrlFetcher, UrlFetchResult
from app.services.url_import_utils import normalize_url, validate_url_for_fetch

_CHARSET_RE = re.compile(r"charset\s*=\s*['\"]?([a-zA-Z0-9_-]+)", re.IGNORECASE)
_META_CHARSET_RE = re.compile(
    r'<meta[^>]+charset\s*=\s*["\']?([a-zA-Z0-9_-]+)',
    re.IGNORECASE,
)
_DEFAULT_USER_AGENT = "RAG-KB-UrlImport/1.0 (+https://github.com/local/rag-kb)"


def _charset_from_content_type(content_type: str | None) -> str | None:
    if not content_type:
        return None
    match = _CHARSET_RE.search(content_type)
    if match:
        return match.group(1).strip().lower()
    return None


def decode_response_body(
    content: bytes,
    *,
    content_type: str | None = None,
    html_snippet: bytes | None = None,
) -> str:
    """Decode bytes using Content-Type charset, meta tag, or utf-8/latin-1 fallback."""
    candidates: list[str] = []
    from_header = _charset_from_content_type(content_type)
    if from_header:
        candidates.append(from_header)
    if html_snippet:
        head = html_snippet[:8192].decode("ascii", errors="ignore")
        meta_match = _META_CHARSET_RE.search(head)
        if meta_match:
            candidates.append(meta_match.group(1).lower())
    candidates.extend(["utf-8", "gb18030", "gbk", "latin-1"])
    seen: set[str] = set()
    for encoding in candidates:
        key = encoding.lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            return content.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return content.decode("utf-8", errors="replace")


class HttpUrlFetcher:
    """Fetch HTML via httpx with timeout and size limits."""

    def __init__(
        self,
        *,
        timeout_sec: float = 15.0,
        max_response_bytes: int = 2_097_152,
        user_agent: str = _DEFAULT_USER_AGENT,
    ) -> None:
        self._timeout_sec = timeout_sec
        self._max_response_bytes = max_response_bytes
        self._user_agent = user_agent

    def fetch(self, url: str) -> UrlFetchResult:
        normalized = normalize_url(url)
        validate_url_for_fetch(normalized)
        try:
            with httpx.Client(
                timeout=self._timeout_sec,
                follow_redirects=True,
                headers={"User-Agent": self._user_agent},
            ) as client:
                response = client.get(normalized)
        except httpx.TimeoutException as exc:
            raise ExternalServiceError(
                message="抓取网页超时，请稍后重试",
                detail=str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise ExternalServiceError(
                message="无法访问该 URL",
                detail=str(exc),
            ) from exc

        if response.status_code >= 400:
            raise ExternalServiceError(
                message=f"网页返回错误状态 {response.status_code}",
                detail=str(response.url),
            )

        raw = response.content
        if len(raw) > self._max_response_bytes:
            raise PayloadTooLargeError(
                message="网页内容超过大小上限",
                detail=f"{len(raw)} bytes",
            )

        content_type = response.headers.get("content-type", "")
        if (
            content_type
            and "html" not in content_type.lower()
            and "text" not in content_type.lower()
        ):
            raise ValidationAppError(
                message="URL 响应不是 HTML 或文本页面",
                detail=content_type.split(";")[0],
            )

        html = decode_response_body(
            raw,
            content_type=content_type,
            html_snippet=raw[:8192],
        )
        final_url = str(response.url)
        return UrlFetchResult(html=html, final_url=final_url)


def create_url_fetcher(settings: Settings | None = None) -> IUrlFetcher:
    """Build HTTP fetcher from settings."""
    cfg = settings or get_settings()
    return HttpUrlFetcher(
        timeout_sec=cfg.url_fetch_timeout_sec,
        max_response_bytes=cfg.url_max_response_bytes,
    )
