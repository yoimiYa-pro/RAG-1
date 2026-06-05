"""Shared domain types used across modules."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

DocumentStatus = Literal["pending", "indexing", "indexed", "failed"]
MessageRole = Literal["user", "assistant"]


class VectorPoint(BaseModel):
    """A vector point to upsert into the vector store."""

    id: str
    vector: list[float]
    payload: dict[str, Any] = Field(default_factory=dict)


class ScoredChunk(BaseModel):
    """A retrieved chunk with similarity score."""

    chunk_id: str
    document_id: str
    content: str
    score: float
    rerank_score: float | None = None
    filename: str | None = None
    position_meta: dict[str, Any] = Field(default_factory=dict)


class ParsedSegment(BaseModel):
    """A parsed document segment with position metadata."""

    text: str
    position_meta: dict[str, Any] = Field(default_factory=dict)


class ChatMessage(BaseModel):
    """LLM chat message."""

    role: Literal["system", "user", "assistant"]
    content: str


class KnowledgeBaseMeta(BaseModel):
    """Knowledge base grouping metadata (IM21)."""

    id: str
    name: str
    description: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DocumentMeta(BaseModel):
    """Document metadata stored in the repository."""

    id: str
    filename: str
    file_type: str
    file_path: str
    file_hash: str
    status: DocumentStatus = "pending"
    chunk_count: int = 0
    kb_id: str = "default"
    tags: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ChunkRecord(BaseModel):
    """Chunk record in the document repository."""

    id: str
    document_id: str
    chunk_index: int
    content: str
    position_meta: dict[str, Any] = Field(default_factory=dict)


class SessionMeta(BaseModel):
    """Chat session metadata."""

    id: str
    title: str | None = None
    archived: bool = False
    title_manual: bool = False
    summary: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MessageRecord(BaseModel):
    """A message in a chat session."""

    id: str
    session_id: str
    role: MessageRole
    content: str
    citations: list[dict[str, Any]] | None = None
    created_at: datetime | None = None


class Citation(BaseModel):
    """Citation attached to an assistant message."""

    index: int = 0
    document_id: str
    filename: str
    position_meta: dict[str, Any] = Field(default_factory=dict)
    snippet: str
    cited: bool = True


QAStageName = Literal["retrieving", "generating"]
QAEventType = Literal["stage", "token", "citations", "done", "error"]


class QAEvent(BaseModel):
    """Streaming QA event for answer_stream / SSE (M4, R2, R3)."""

    event: QAEventType
    stage: QAStageName | None = None
    delta: str | None = None
    citations: list[Citation] | None = None
    cited_indices: list[int] | None = None
    message_id: str | None = None
    session_title: str | None = None
    content: str | None = None
    code: str | None = None
    message: str | None = None
    followup_suggestions: list[str] | None = None


class IngestFile(BaseModel):
    """Uploaded file payload for ingestion orchestration."""

    content: bytes
    filename: str
    kb_id: str | None = None
    tags: list[str] | None = None


class IngestWarning(BaseModel):
    """Non-blocking ingest advisory (IM24)."""

    code: Literal["near_duplicate"] = "near_duplicate"
    message: str
    similar_document_id: str
    similar_filename: str | None = None
    similarity_score: float


class IngestResult(BaseModel):
    """Result of document ingestion."""

    document_id: str
    chunk_count: int
    status: DocumentStatus
    skipped: bool = False
    warnings: list[IngestWarning] = Field(default_factory=list)
