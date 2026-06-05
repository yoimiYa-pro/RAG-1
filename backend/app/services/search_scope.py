"""Search scope filter builder (IM10)."""

from __future__ import annotations

from typing import Any

from app.interfaces.search_scope import ISearchScopeFilterBuilder


def normalize_scope_list(values: list[str] | None) -> list[str]:
    """Strip, dedupe, and drop empty scope entries."""
    if not values:
        return []
    seen: set[str] = set()
    normalized: list[str] = []
    for raw in values:
        item = raw.strip()
        if not item or item in seen:
            continue
        seen.add(item)
        normalized.append(item)
    return normalized


class DefaultSearchScopeFilterBuilder:
    """Build structured filter for Qdrant MatchAny semantics."""

    def build_filter(
        self,
        document_ids: list[str] | None,
        tags: list[str] | None,
        kb_ids: list[str] | None = None,
    ) -> dict[str, Any] | None:
        doc_ids = normalize_scope_list(document_ids)
        tag_list = normalize_scope_list(tags)
        kb_list = normalize_scope_list(kb_ids)
        if not doc_ids and not tag_list and not kb_list:
            return None
        result: dict[str, Any] = {}
        if doc_ids:
            result["document_ids"] = doc_ids
        if tag_list:
            result["tags"] = tag_list
        if kb_list:
            result["kb_ids"] = kb_list
        return result


def parse_tags_form(value: str | None) -> list[str]:
    """Parse comma-separated tags from multipart form."""
    if not value:
        return []
    parts = [part.strip() for part in value.split(",")]
    return normalize_scope_list(parts)


def create_search_scope_filter_builder() -> ISearchScopeFilterBuilder:
    """Factory for default scope filter builder."""
    return DefaultSearchScopeFilterBuilder()
