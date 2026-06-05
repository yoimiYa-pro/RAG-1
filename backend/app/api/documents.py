"""Document REST endpoints (M2)."""

from __future__ import annotations

from fastapi import APIRouter, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import (
    DocumentRepoDep,
    FileStoreDep,
    IngestionDep,
    KnowledgeBaseRepoDep,
    UploadGuardDep,
    VectorStoreDep,
)
from app.config import get_settings
from app.exceptions import NotFoundError
from app.schemas.api import (
    DocumentDeleteResponse,
    DocumentListItem,
    DocumentReindexResponse,
    DocumentTextPreviewResponse,
    DocumentUploadResponse,
    ImportUrlRequest,
    UpdateDocumentRequest,
    UpdateDocumentResponse,
)
from app.schemas.types import IngestFile
from app.services.document_raw import media_type_for_document, resolve_document_raw_path
from app.services.document_text_preview import extract_document_text_preview
from app.services.search_scope import normalize_scope_list, parse_tags_form

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile,
    upload_guard: UploadGuardDep,
    ingestion: IngestionDep,
    kb_repo: KnowledgeBaseRepoDep,
    kb_id: str | None = Form(default=None),
    tags: str | None = Form(default=None),
) -> DocumentUploadResponse:
    """Upload a single file and run the ingestion pipeline."""
    settings = get_settings()
    resolved_kb_id = settings.default_kb_id
    resolved_tags: list[str] = []
    if settings.multi_kb_enabled:
        candidate = (kb_id or settings.default_kb_id).strip() or settings.default_kb_id
        if kb_repo.get_knowledge_base(candidate) is None:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        resolved_kb_id = candidate
        resolved_tags = parse_tags_form(tags)
    content = await upload_guard.read_upload(file)
    filename = file.filename or "upload"
    result = await ingestion.ingest(
        IngestFile(
            content=content,
            filename=filename,
            kb_id=resolved_kb_id,
            tags=resolved_tags,
        ),
    )
    return DocumentUploadResponse(
        document_id=result.document_id,
        filename=filename,
        chunk_count=result.chunk_count,
        status=result.status,
        warnings=result.warnings,
    )


@router.post("/import-url", response_model=DocumentUploadResponse)
async def import_url_document(
    body: ImportUrlRequest,
    ingestion: IngestionDep,
    document_repo: DocumentRepoDep,
    kb_repo: KnowledgeBaseRepoDep,
) -> DocumentUploadResponse:
    """Import a web page by URL into the knowledge base (IM22)."""
    settings = get_settings()
    if not settings.url_import_enabled:
        raise HTTPException(status_code=404, detail="URL import is disabled")
    resolved_kb_id = settings.default_kb_id
    resolved_tags: list[str] = []
    if settings.multi_kb_enabled:
        candidate = (body.kb_id or settings.default_kb_id).strip() or settings.default_kb_id
        if kb_repo.get_knowledge_base(candidate) is None:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        resolved_kb_id = candidate
        if body.tags is not None:
            resolved_tags = normalize_scope_list(body.tags)
    result = await ingestion.ingest_url(
        body.url,
        kb_id=resolved_kb_id,
        tags=resolved_tags,
    )
    doc = document_repo.get_document(result.document_id)
    filename = doc.filename if doc is not None else body.url
    return DocumentUploadResponse(
        document_id=result.document_id,
        filename=filename,
        chunk_count=result.chunk_count,
        status=result.status,
        warnings=result.warnings,
    )


@router.get("", response_model=list[DocumentListItem])
def list_documents(document_repo: DocumentRepoDep) -> list[DocumentListItem]:
    """List all indexed documents."""
    return [
        DocumentListItem(
            document_id=doc.id,
            filename=doc.filename,
            file_type=doc.file_type,
            status=doc.status,
            chunk_count=doc.chunk_count,
            kb_id=doc.kb_id,
            tags=list(doc.tags),
            created_at=doc.created_at,
        )
        for doc in document_repo.list_documents()
    ]


@router.patch("/{document_id}", response_model=UpdateDocumentResponse)
def update_document_scope(
    document_id: str,
    body: UpdateDocumentRequest,
    document_repo: DocumentRepoDep,
    kb_repo: KnowledgeBaseRepoDep,
    vector_store: VectorStoreDep,
) -> UpdateDocumentResponse:
    """Update document knowledge base and tags (IM21)."""
    settings = get_settings()
    if not settings.multi_kb_enabled:
        raise HTTPException(status_code=404, detail="Multi knowledge base is disabled")
    existing = document_repo.get_document(document_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Document not found")
    kb_id = existing.kb_id
    doc_tags = list(existing.tags)
    if body.kb_id is not None:
        candidate = body.kb_id.strip()
        if not candidate:
            raise HTTPException(status_code=422, detail="kb_id cannot be empty")
        if kb_repo.get_knowledge_base(candidate) is None:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        kb_id = candidate
    if body.tags is not None:
        doc_tags = normalize_scope_list(body.tags)
    updated = existing.model_copy(
        update={
            "kb_id": kb_id,
            "tags": doc_tags,
        },
    )
    try:
        document_repo.update_document(updated)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Document not found") from None
    if existing.status == "indexed":
        vector_store.update_payload_by_document(
            document_id,
            {"kb_id": kb_id, "tags": doc_tags},
        )
    return UpdateDocumentResponse(
        document_id=document_id,
        kb_id=kb_id,
        tags=doc_tags,
    )


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(
    document_id: str,
    ingestion: IngestionDep,
) -> DocumentDeleteResponse:
    """Delete document vectors, metadata, and stored file."""
    ingestion.delete_document(document_id)
    return DocumentDeleteResponse(deleted=True)


@router.post("/{document_id}/reindex", response_model=DocumentReindexResponse)
async def reindex_document(
    document_id: str,
    ingestion: IngestionDep,
) -> DocumentReindexResponse:
    """Delete old chunks/vectors and re-run ingestion (R4)."""
    result = await ingestion.reindex_document(document_id)
    return DocumentReindexResponse(
        document_id=result.document_id,
        chunk_count=result.chunk_count,
        status=result.status,
        warnings=result.warnings,
    )


@router.get("/{document_id}/text", response_model=DocumentTextPreviewResponse)
def get_document_text_preview(
    document_id: str,
    document_repo: DocumentRepoDep,
    file_store: FileStoreDep,
) -> DocumentTextPreviewResponse:
    """Return extracted plain text for non-PDF source preview (IM27)."""
    if not get_settings().pdf_source_preview_enabled:
        raise HTTPException(status_code=404, detail="Document source preview is disabled")
    doc, content = extract_document_text_preview(
        document_id,
        document_repo=document_repo,
        file_store=file_store,
    )
    return DocumentTextPreviewResponse(
        document_id=doc.id,
        filename=doc.filename,
        file_type=doc.file_type,
        content=content,
    )


@router.get("/{document_id}/raw")
def get_document_raw(
    document_id: str,
    document_repo: DocumentRepoDep,
    file_store: FileStoreDep,
) -> FileResponse:
    """Stream the original uploaded file (IM27, requires ``pdf_source_preview_enabled``)."""
    if not get_settings().pdf_source_preview_enabled:
        raise HTTPException(status_code=404, detail="Document raw preview is disabled")
    doc, path = resolve_document_raw_path(
        document_id,
        document_repo=document_repo,
        file_store=file_store,
    )
    return FileResponse(
        path=path,
        media_type=media_type_for_document(doc),
        filename=doc.filename,
        content_disposition_type="inline",
    )
