"""Resolve stored document files for raw download (IM27)."""

from __future__ import annotations

from pathlib import Path

from app.exceptions import NotFoundError
from app.interfaces import IDocumentRepository, IFileStore
from app.schemas.types import DocumentMeta

_FILE_TYPE_MEDIA: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "md": "text/markdown; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
}


def media_type_for_document(doc: DocumentMeta) -> str:
    """Return Content-Type for a stored document."""
    file_type = doc.file_type.strip().lower()
    if file_type in _FILE_TYPE_MEDIA:
        return _FILE_TYPE_MEDIA[file_type]
    suffix = Path(doc.filename).suffix.lower().lstrip(".")
    if suffix in _FILE_TYPE_MEDIA:
        return _FILE_TYPE_MEDIA[suffix]
    return "application/octet-stream"


def resolve_document_raw_path(
    document_id: str,
    *,
    document_repo: IDocumentRepository,
    file_store: IFileStore,
) -> tuple[DocumentMeta, Path]:
    """Return document metadata and on-disk path for raw file streaming."""
    doc = document_repo.get_document(document_id)
    if doc is None:
        raise NotFoundError(
            message="文档不存在",
            detail=f"document_id={document_id}",
        )
    try:
        path_str = file_store.get_path(document_id)
    except NotFoundError:
        if doc.file_path and Path(doc.file_path).is_file():
            path_str = doc.file_path
        else:
            raise
    path = Path(path_str)
    if not path.is_file():
        raise NotFoundError(
            message="文件不存在",
            detail=f"document_id={document_id}",
        )
    return doc, path
