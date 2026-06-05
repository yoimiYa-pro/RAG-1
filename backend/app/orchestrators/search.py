"""Natural language search orchestration (R1)."""

from __future__ import annotations

import logging
from typing import Any

from app.exceptions import ValidationAppError
from app.interfaces import IDocumentRepository
from app.interfaces.search_scope import ISearchScopeFilterBuilder
from app.orchestrators.rag_qa import resolve_filename
from app.schemas.types import ScoredChunk
from app.services.retrieval import RetrievalService
from app.services.search_scope import create_search_scope_filter_builder

logger = logging.getLogger("rag_kb")


class SearchOrchestrator:
    """Return retrieved chunks without LLM generation."""

    def __init__(
        self,
        retrieval: RetrievalService,
        document_repo: IDocumentRepository,
        *,
        top_k: int | None = None,
        scoped_qa_enabled: bool = False,
        multi_kb_enabled: bool = False,
        scope_filter_builder: ISearchScopeFilterBuilder | None = None,
    ) -> None:
        self._retrieval = retrieval
        self._document_repo = document_repo
        self._top_k = top_k
        self._scoped_qa_enabled = scoped_qa_enabled
        self._multi_kb_enabled = multi_kb_enabled
        self._scope_filter_builder = scope_filter_builder or create_search_scope_filter_builder()

    def _resolve_retrieval_filter(
        self,
        document_ids: list[str] | None,
        tags: list[str] | None,
        kb_ids: list[str] | None,
    ) -> dict[str, Any] | None:
        if not self._scoped_qa_enabled and not self._multi_kb_enabled:
            return None
        scope_docs = document_ids if self._scoped_qa_enabled else None
        scope_tags = tags if self._scoped_qa_enabled else None
        scope_kbs = kb_ids if self._multi_kb_enabled else None
        return self._scope_filter_builder.build_filter(scope_docs, scope_tags, scope_kbs)

    def search(
        self,
        query: str,
        *,
        top_k: int | None = None,
        document_ids: list[str] | None = None,
        tags: list[str] | None = None,
        kb_ids: list[str] | None = None,
    ) -> list[ScoredChunk]:
        """Run vector search and return scored chunks."""
        query = query.strip()
        if not query:
            raise ValidationAppError(message="搜索关键词不能为空")
        k = top_k if top_k is not None else self._top_k
        retrieval_filter = self._resolve_retrieval_filter(document_ids, tags, kb_ids)
        chunks = self._retrieval.retrieve(query, top_k=k, filter=retrieval_filter)
        enriched = [
            chunk.model_copy(update={"filename": resolve_filename(chunk, self._document_repo)})
            if not chunk.filename
            else chunk
            for chunk in chunks
        ]
        logger.info("search completed query_len=%s result_count=%s", len(query), len(enriched))
        return enriched


def create_search_orchestrator(
    retrieval: RetrievalService,
    document_repo: IDocumentRepository,
    *,
    top_k: int | None = None,
    scoped_qa_enabled: bool = False,
    multi_kb_enabled: bool = False,
    scope_filter_builder: ISearchScopeFilterBuilder | None = None,
) -> SearchOrchestrator:
    """Build search orchestrator with injectable dependencies."""
    return SearchOrchestrator(
        retrieval=retrieval,
        document_repo=document_repo,
        top_k=top_k,
        scoped_qa_enabled=scoped_qa_enabled,
        multi_kb_enabled=multi_kb_enabled,
        scope_filter_builder=scope_filter_builder,
    )
