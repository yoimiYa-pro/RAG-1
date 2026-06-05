"""REST API request/response DTOs (M2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.types import Citation, DocumentStatus, IngestWarning
from app.services.search_scope import normalize_scope_list


class DocumentUploadResponse(BaseModel):
    """Response for POST /api/documents."""

    document_id: str
    filename: str
    chunk_count: int
    status: DocumentStatus
    warnings: list[IngestWarning] = Field(default_factory=list)


class ImportUrlRequest(BaseModel):
    """Body for POST /api/documents/import-url (IM22)."""

    url: str = Field(min_length=1)
    kb_id: str | None = None
    tags: list[str] | None = None

    @field_validator("tags", mode="before")
    @classmethod
    def _normalize_tags(cls, value: object) -> list[str] | None:
        if value is None:
            return None
        if not isinstance(value, list):
            msg = "tags must be a list of strings"
            raise ValueError(msg)
        return normalize_scope_list([str(item) for item in value])


class DocumentListItem(BaseModel):
    """Single document in GET /api/documents."""

    document_id: str
    filename: str
    file_type: str
    status: DocumentStatus
    chunk_count: int
    kb_id: str = "default"
    tags: list[str] = Field(default_factory=list)
    created_at: datetime | None = None


class UpdateDocumentRequest(BaseModel):
    """Body for PATCH /api/documents/{document_id} (IM21)."""

    kb_id: str | None = None
    tags: list[str] | None = None

    @field_validator("tags", mode="before")
    @classmethod
    def _normalize_tags(cls, value: object) -> list[str] | None:
        if value is None:
            return None
        if not isinstance(value, list):
            msg = "tags must be a list of strings"
            raise ValueError(msg)
        normalized = normalize_scope_list([str(item) for item in value])
        return normalized


class UpdateDocumentResponse(BaseModel):
    """Response for PATCH /api/documents/{document_id}."""

    document_id: str
    kb_id: str
    tags: list[str] = Field(default_factory=list)


class KnowledgeBaseListItem(BaseModel):
    """Single knowledge base in list/detail responses."""

    kb_id: str
    name: str
    description: str | None = None
    document_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CreateKnowledgeBaseRequest(BaseModel):
    """Body for POST /api/knowledge-bases."""

    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    kb_id: str | None = Field(default=None, min_length=1, max_length=64)


class UpdateKnowledgeBaseRequest(BaseModel):
    """Body for PATCH /api/knowledge-bases/{kb_id}."""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)


class KnowledgeBaseMutationResponse(BaseModel):
    """Response for KB create/update/delete."""

    kb_id: str
    name: str
    description: str | None = None
    deleted: bool = False


class DocumentDeleteResponse(BaseModel):
    """Response for DELETE /api/documents/{document_id}."""

    deleted: bool = True


class CreateSessionRequest(BaseModel):
    """Body for POST /api/sessions."""

    title: str | None = None


class CreateSessionResponse(BaseModel):
    """Response for POST /api/sessions."""

    session_id: str
    title: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class SessionListItem(BaseModel):
    """Single session in GET /api/sessions."""

    session_id: str
    title: str | None = None
    archived: bool = False
    title_manual: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class UpdateSessionRequest(BaseModel):
    """Body for PATCH /api/sessions/{session_id}."""

    title: str = Field(min_length=1, max_length=64)


class ArchiveSessionRequest(BaseModel):
    """Body for POST /api/sessions/{session_id}/archive."""

    archived: bool = True


class SessionMutationResponse(BaseModel):
    """Response for session update/archive/delete."""

    session_id: str
    title: str | None = None
    archived: bool = False
    title_manual: bool = False
    deleted: bool = False


class MessageListItem(BaseModel):
    """Single message in GET /api/sessions/{session_id}/messages."""

    role: str
    content: str
    citations: list[dict[str, Any]] | None = None
    created_at: datetime | None = None


class ChatRequest(BaseModel):
    """Body for POST /api/chat."""

    session_id: str
    question: str = Field(min_length=1)
    document_ids: list[str] | None = None
    tags: list[str] | None = None
    kb_ids: list[str] | None = None

    @field_validator("document_ids", "tags", "kb_ids", mode="before")
    @classmethod
    def _normalize_scope_fields(cls, value: object) -> list[str] | None:
        if value is None:
            return None
        if not isinstance(value, list):
            msg = "document_ids/tags/kb_ids must be a list of strings"
            raise ValueError(msg)
        normalized = normalize_scope_list([str(item) for item in value])
        return normalized or None


class ChatTokenData(BaseModel):
    delta: str


class ChatCitationsData(BaseModel):
    citations: list[Citation]


class ChatDoneData(BaseModel):
    message_id: str


class ChatErrorData(BaseModel):
    code: str
    message: str


class SearchRequest(BaseModel):
    """Body for POST /api/search (R1)."""

    query: str = Field(min_length=1)
    top_k: int | None = Field(default=None, ge=1, le=50)
    document_ids: list[str] | None = None
    tags: list[str] | None = None
    kb_ids: list[str] | None = None

    @field_validator("document_ids", "tags", "kb_ids", mode="before")
    @classmethod
    def _normalize_scope_fields(cls, value: object) -> list[str] | None:
        if value is None:
            return None
        if not isinstance(value, list):
            msg = "document_ids/tags/kb_ids must be a list of strings"
            raise ValueError(msg)
        normalized = normalize_scope_list([str(item) for item in value])
        return normalized or None


class SearchFragment(BaseModel):
    """Single search hit."""

    chunk_id: str
    document_id: str
    content: str
    score: float
    filename: str | None = None
    position_meta: dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    """Response for POST /api/search."""

    fragments: list[SearchFragment]


class SummarizeRequest(BaseModel):
    """Body for POST /api/summarize (R2)."""

    document_id: str | None = None
    topic: str | None = None


class WriteRequest(BaseModel):
    """Body for POST /api/write (R3)."""

    topic: str = Field(min_length=1)
    requirements: str | None = None


class DocumentReindexResponse(BaseModel):
    """Response for POST /api/documents/{document_id}/reindex (R4)."""

    document_id: str
    chunk_count: int
    status: DocumentStatus
    warnings: list[IngestWarning] = Field(default_factory=list)


class DocumentTextPreviewResponse(BaseModel):
    """Response for GET /api/documents/{document_id}/text (IM27 text preview)."""

    document_id: str
    filename: str
    file_type: str
    content: str


class FeatureFlagsResponse(BaseModel):
    """Public feature flags for GET /api/config/features (IM27, IM21, IM22)."""

    pdf_source_preview_enabled: bool = False
    multi_kb_enabled: bool = False
    scoped_qa_enabled: bool = False
    url_import_enabled: bool = False
    folder_watch_enabled: bool = False
    near_duplicate_detection_enabled: bool = False
    conversation_export_enabled: bool = False
    followup_suggestions_enabled: bool = False
    voice_input_enabled: bool = False
    tts_enabled: bool = False
    knowledge_graph_enabled: bool = False
    multimodal_enabled: bool = False
