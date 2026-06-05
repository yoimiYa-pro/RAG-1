"""HTML main-content extraction (IM22, stdlib only)."""

from __future__ import annotations

import re
from html.parser import HTMLParser

from app.interfaces.web_extractor import IWebContentExtractor, WebExtractResult

_STRIP_TAGS = frozenset(
    {
        "script",
        "style",
        "nav",
        "header",
        "footer",
        "aside",
        "noscript",
        "iframe",
        "svg",
    },
)
_PREFER_CONTAINERS = ("article", "main")
_BLOCK_BREAK_TAGS = frozenset(
    {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section"},
)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


def _collapse_whitespace(text: str) -> str:
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _extract_title_from_html(html: str) -> str | None:
    match = _TITLE_RE.search(html)
    if not match:
        return None
    title = _TAG_RE.sub("", match.group(1))
    title = re.sub(r"\s+", " ", title).strip()
    return title or None


class _MainContentParser(HTMLParser):
    """Collect text from preferred containers, skipping chrome tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_preferred = False
        self._preferred_depth = 0
        self._parts: list[str] = []
        self._fallback_parts: list[str] = []
        self._active_stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        self._active_stack.append(lower)
        if lower in _STRIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if lower in _PREFER_CONTAINERS and not self._in_preferred:
            self._in_preferred = True
            self._preferred_depth = 1
            return
        if self._in_preferred:
            self._preferred_depth += 1
        if lower in _BLOCK_BREAK_TAGS:
            target = self._parts if self._in_preferred else self._fallback_parts
            if target and not target[-1].endswith("\n"):
                target.append("\n")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if self._active_stack and self._active_stack[-1] == lower:
            self._active_stack.pop()
        if lower in _STRIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if self._in_preferred and lower in _PREFER_CONTAINERS:
            self._in_preferred = False
            self._preferred_depth = 0
            return
        if self._in_preferred and self._preferred_depth > 0:
            self._preferred_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth or not data.strip():
            return
        piece = data.strip()
        if self._in_preferred:
            self._parts.append(piece)
        else:
            self._fallback_parts.append(piece)

    def get_text(self) -> str:
        joined = " ".join(self._parts) if self._parts else " ".join(self._fallback_parts)
        return _collapse_whitespace(joined)


def extract_main_text_from_html(html: str) -> tuple[str, str | None]:
    """Return main body text and optional page title."""
    title = _extract_title_from_html(html)
    parser = _MainContentParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        plain = _TAG_RE.sub(" ", html)
        return _collapse_whitespace(plain), title
    text = parser.get_text()
    if not text.strip():
        plain = _TAG_RE.sub(" ", html)
        text = _collapse_whitespace(plain)
    return text, title


class HtmlWebContentExtractor:
    """Strip navigation/ads and return article-like text."""

    def extract(self, html: str, *, page_url: str | None = None) -> WebExtractResult:
        del page_url  # reserved for future site-specific rules
        text, title = extract_main_text_from_html(html)
        return WebExtractResult(text=text, title=title)


def create_web_content_extractor() -> IWebContentExtractor:
    """Factory for default HTML extractor."""
    return HtmlWebContentExtractor()
