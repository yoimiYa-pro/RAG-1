"""Knowledge graph API (IM33, default OFF)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import DocumentRepoDep
from app.config import get_settings
from app.schemas.types import ChunkRecord
from app.services.knowledge_graph import (
    KnowledgeGraphData,
    build_knowledge_graph,
    filter_documents_for_graph,
)
from app.services.search_scope import normalize_scope_list

router = APIRouter(prefix="/knowledge-graph", tags=["knowledge-graph"])


@router.get("", response_model=KnowledgeGraphData)
def get_knowledge_graph(
    document_repo: DocumentRepoDep,
    document_ids: Annotated[list[str] | None, Query()] = None,
    kb_ids: Annotated[list[str] | None, Query()] = None,
    top_entities: Annotated[int | None, Query(ge=1, le=500)] = None,
    min_cooccur_weight: Annotated[int | None, Query(ge=1, le=100)] = None,
    min_entity_freq: Annotated[int | None, Query(ge=1, le=100)] = None,
    edge_kinds: Annotated[list[str] | None, Query()] = None,
    include_documents: Annotated[bool, Query()] = False,
) -> KnowledgeGraphData:
    """Return entity co-occurrence graph as nodes/edges JSON."""
    settings = get_settings()
    if not settings.knowledge_graph_enabled:
        raise HTTPException(status_code=404, detail="Knowledge graph is disabled")

    scope_doc_ids = normalize_scope_list(document_ids)
    scope_kb_ids = normalize_scope_list(kb_ids)
    documents = filter_documents_for_graph(
        document_repo.list_documents(),
        document_ids=scope_doc_ids,
        kb_ids=scope_kb_ids,
    )

    chunks_by_document: dict[str, list[ChunkRecord]] = {}
    for doc in documents:
        chunks_by_document[doc.id] = document_repo.list_chunks_for_document(
            doc.id,
            limit=settings.knowledge_graph_max_chunks_per_document,
        )

    return build_knowledge_graph(
        documents,
        chunks_by_document,
        max_nodes=settings.knowledge_graph_max_nodes,
        max_edges=settings.knowledge_graph_max_edges,
        min_entity_freq=min_entity_freq or settings.knowledge_graph_min_entity_freq,
        min_cooccur_weight=min_cooccur_weight or settings.knowledge_graph_min_cooccur_weight,
        top_entities=top_entities or settings.knowledge_graph_top_entities,
        edge_kinds=edge_kinds,
        include_documents=include_documents,
    )
