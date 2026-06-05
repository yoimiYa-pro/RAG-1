"""Web page main-content extraction abstraction (IM22)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class WebExtractResult:
    """Extracted readable text from HTML."""

    text: str
    title: str | None = None


@runtime_checkable
class IWebContentExtractor(Protocol):
    """Strip boilerplate and return article-like body text."""

    def extract(self, html: str, *, page_url: str | None = None) -> WebExtractResult:
        """Parse HTML and return main content."""
