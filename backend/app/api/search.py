"""Natural language search endpoint (R1)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import SearchDep
from app.schemas.api import SearchFragment, SearchRequest, SearchResponse

router = APIRouter(tags=["search"])


@router.post("/search", response_model=SearchResponse)
def natural_language_search(
    body: SearchRequest,
    search: SearchDep,
) -> SearchResponse:
    """Return retrieved chunks without LLM."""
    chunks = search.search(
        body.query,
        top_k=body.top_k,
        document_ids=body.document_ids,
        tags=body.tags,
        kb_ids=body.kb_ids,
    )
    fragments = [
        SearchFragment(
            chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            content=chunk.content,
            score=chunk.score,
            filename=chunk.filename,
            position_meta=chunk.position_meta,
        )
        for chunk in chunks
    ]
    return SearchResponse(fragments=fragments)
