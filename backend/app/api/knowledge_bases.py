"""Knowledge base CRUD endpoints (IM21)."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException

from app.api.deps import KnowledgeBaseRepoDep
from app.config import get_settings
from app.exceptions import AppError, NotFoundError
from app.schemas.api import (
    CreateKnowledgeBaseRequest,
    KnowledgeBaseListItem,
    KnowledgeBaseMutationResponse,
    UpdateKnowledgeBaseRequest,
)
from app.schemas.types import KnowledgeBaseMeta

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])

_KB_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def _require_multi_kb() -> None:
    if not get_settings().multi_kb_enabled:
        raise HTTPException(status_code=404, detail="Multi knowledge base is disabled")


def _normalize_kb_id(raw: str | None) -> str:
    if raw is None or not raw.strip():
        return str(uuid.uuid4())
    kb_id = raw.strip()
    if kb_id == "default" or not _KB_ID_PATTERN.match(kb_id):
        raise HTTPException(status_code=422, detail="Invalid knowledge base id")
    return kb_id


def _to_list_item(
    meta: KnowledgeBaseMeta,
    *,
    document_count: int,
) -> KnowledgeBaseListItem:
    return KnowledgeBaseListItem(
        kb_id=meta.id,
        name=meta.name,
        description=meta.description,
        document_count=document_count,
        created_at=meta.created_at,
        updated_at=meta.updated_at,
    )


@router.get("", response_model=list[KnowledgeBaseListItem])
def list_knowledge_bases(
    kb_repo: KnowledgeBaseRepoDep,
) -> list[KnowledgeBaseListItem]:
    """List all knowledge bases."""
    _require_multi_kb()
    return [
        _to_list_item(meta, document_count=kb_repo.count_documents(meta.id))
        for meta in kb_repo.list_knowledge_bases()
    ]


@router.post("", response_model=KnowledgeBaseMutationResponse)
def create_knowledge_base(
    body: CreateKnowledgeBaseRequest,
    kb_repo: KnowledgeBaseRepoDep,
) -> KnowledgeBaseMutationResponse:
    """Create a new knowledge base."""
    _require_multi_kb()
    kb_id = _normalize_kb_id(body.kb_id)
    if kb_repo.get_knowledge_base(kb_id) is not None:
        raise HTTPException(status_code=409, detail="Knowledge base already exists")
    now = datetime.now(UTC)
    meta = KnowledgeBaseMeta(
        id=kb_id,
        name=body.name.strip(),
        description=body.description,
        created_at=now,
        updated_at=now,
    )
    kb_repo.create_knowledge_base(meta)
    return KnowledgeBaseMutationResponse(
        kb_id=meta.id,
        name=meta.name,
        description=meta.description,
    )


@router.patch("/{kb_id}", response_model=KnowledgeBaseMutationResponse)
def update_knowledge_base(
    kb_id: str,
    body: UpdateKnowledgeBaseRequest,
    kb_repo: KnowledgeBaseRepoDep,
) -> KnowledgeBaseMutationResponse:
    """Update knowledge base metadata."""
    _require_multi_kb()
    existing = kb_repo.get_knowledge_base(kb_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    name = body.name.strip() if body.name is not None else existing.name
    description = body.description if body.description is not None else existing.description
    updated = existing.model_copy(
        update={
            "name": name,
            "description": description,
            "updated_at": datetime.now(UTC),
        },
    )
    try:
        kb_repo.update_knowledge_base(updated)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from None
    return KnowledgeBaseMutationResponse(
        kb_id=updated.id,
        name=updated.name,
        description=updated.description,
    )


@router.delete("/{kb_id}", response_model=KnowledgeBaseMutationResponse)
def delete_knowledge_base(
    kb_id: str,
    kb_repo: KnowledgeBaseRepoDep,
) -> KnowledgeBaseMutationResponse:
    """Delete an empty knowledge base."""
    _require_multi_kb()
    existing = kb_repo.get_knowledge_base(kb_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    try:
        kb_repo.delete_knowledge_base(kb_id)
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from None
    return KnowledgeBaseMutationResponse(
        kb_id=kb_id,
        name=existing.name,
        description=existing.description,
        deleted=True,
    )
