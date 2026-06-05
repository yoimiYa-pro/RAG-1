"""URL fetch abstraction (IM22)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class UrlFetchResult:
    """Raw HTML fetched from a URL."""

    html: str
    final_url: str


@runtime_checkable
class IUrlFetcher(Protocol):
    """Fetch web page HTML for URL import."""

    def fetch(self, url: str) -> UrlFetchResult:
        """Download page body; raises AppError on failure."""
