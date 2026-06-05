"""Session REST endpoints (M2)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.api.deps import ConversationDep
from app.config import get_settings
from app.exceptions import NotFoundError
from app.orchestrators.conversation import ConversationManager
from app.schemas.api import (
    ArchiveSessionRequest,
    CreateSessionRequest,
    CreateSessionResponse,
    MessageListItem,
    SessionListItem,
    SessionMutationResponse,
    UpdateSessionRequest,
)
from app.services.conversation_export import (
    build_session_markdown,
    content_disposition_attachment,
    export_filename,
)
from app.services.session_title import normalize_title, truncate_title

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _require_session(conversation: ConversationManager, session_id: str) -> None:
    if conversation.get_session(session_id) is None:
        raise NotFoundError(
            message="会话不存在",
            detail=f"session_id={session_id}",
        )


def _to_list_item(meta: object) -> SessionListItem:
    from app.schemas.types import SessionMeta

    assert isinstance(meta, SessionMeta)
    return SessionListItem(
        session_id=meta.id,
        title=meta.title,
        archived=meta.archived,
        title_manual=meta.title_manual,
        created_at=meta.created_at,
        updated_at=meta.updated_at,
    )


def _to_mutation(meta: object, *, deleted: bool = False) -> SessionMutationResponse:
    from app.schemas.types import SessionMeta

    assert isinstance(meta, SessionMeta)
    return SessionMutationResponse(
        session_id=meta.id,
        title=meta.title,
        archived=meta.archived,
        title_manual=meta.title_manual,
        deleted=deleted,
    )


@router.post("", response_model=CreateSessionResponse)
def create_session(
    body: CreateSessionRequest,
    conversation: ConversationDep,
) -> CreateSessionResponse:
    """Create a new chat session."""
    session_id = conversation.create_session(body.title)
    created = conversation.get_session(session_id)
    title = created.title if created is not None else body.title
    return CreateSessionResponse(
        session_id=session_id,
        title=title,
        created_at=created.created_at if created is not None else None,
        updated_at=created.updated_at if created is not None else None,
    )


@router.get("", response_model=list[SessionListItem])
def list_sessions(
    conversation: ConversationDep,
    archived: bool = Query(default=False, description="List archived sessions when true"),
) -> list[SessionListItem]:
    """List chat sessions (active or archived)."""
    return [_to_list_item(s) for s in conversation.list_sessions(archived=archived)]


@router.patch("/{session_id}", response_model=SessionMutationResponse)
def update_session(
    session_id: str,
    body: UpdateSessionRequest,
    conversation: ConversationDep,
) -> SessionMutationResponse:
    """Manually rename a session (disables auto title updates)."""
    _require_session(conversation, session_id)
    title = normalize_title(
        body.title,
        fallback=truncate_title(body.title),
        max_len=64,
    )
    conversation.update_session_title(session_id, title, manual=True)
    updated = conversation.get_session(session_id)
    assert updated is not None
    return _to_mutation(updated)


@router.post("/{session_id}/archive", response_model=SessionMutationResponse)
def archive_session(
    session_id: str,
    body: ArchiveSessionRequest,
    conversation: ConversationDep,
) -> SessionMutationResponse:
    """Archive or restore a session."""
    _require_session(conversation, session_id)
    conversation.set_session_archived(session_id, archived=body.archived)
    updated = conversation.get_session(session_id)
    assert updated is not None
    return _to_mutation(updated)


@router.delete("/{session_id}", response_model=SessionMutationResponse)
def delete_session(
    session_id: str,
    conversation: ConversationDep,
) -> SessionMutationResponse:
    """Permanently delete a session and its messages."""
    existing = conversation.get_session(session_id)
    if existing is None:
        raise NotFoundError(
            message="会话不存在",
            detail=f"session_id={session_id}",
        )
    conversation.delete_session(session_id)
    return SessionMutationResponse(
        session_id=session_id,
        title=existing.title,
        archived=existing.archived,
        title_manual=existing.title_manual,
        deleted=True,
    )


@router.get("/{session_id}/messages", response_model=list[MessageListItem])
def get_session_messages(
    session_id: str,
    conversation: ConversationDep,
) -> list[MessageListItem]:
    """Return chronological messages for a session."""
    _require_session(conversation, session_id)
    return [
        MessageListItem(
            role=msg.role,
            content=msg.content,
            citations=msg.citations,
            created_at=msg.created_at,
        )
        for msg in conversation.get_history(session_id)
    ]


@router.get("/{session_id}/export")
def export_session(
    session_id: str,
    conversation: ConversationDep,
    format: str = Query(default="md", alias="format", description="Export format (md only)"),
) -> Response:
    """Export session messages and citations as Markdown (IM28)."""
    if not get_settings().conversation_export_enabled:
        raise HTTPException(status_code=404, detail="Conversation export is disabled")
    if format != "md":
        raise HTTPException(status_code=400, detail=f"Unsupported export format: {format}")
    session = conversation.get_session(session_id)
    if session is None:
        raise NotFoundError(
            message="会话不存在",
            detail=f"session_id={session_id}",
        )
    body = build_session_markdown(
        session=session,
        messages=conversation.get_history(session_id),
    )
    filename = export_filename(session)
    return Response(
        content=body,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": content_disposition_attachment(filename)},
    )
