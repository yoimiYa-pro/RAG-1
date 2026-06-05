"""Extract plain text for non-PDF source preview (IM27 extension)."""

from __future__ import annotations

from app.exceptions import ValidationAppError
from app.interfaces import IDocumentRepository, IFileStore
from app.orchestrators.rag_qa import format_position_label
from app.schemas.types import DocumentMeta, ParsedSegment
from app.services.document_raw import resolve_document_raw_path
from app.services.parser_langchain import LangchainDocumentParser, create_document_parser, file_extension

_TEXT_PREVIEW_EXTENSIONS = frozenset({".md", ".markdown", ".txt", ".docx", ".pptx", ".xlsx"})


def supports_text_preview(filename: str) -> bool:
    """Return True when the file can be previewed as extracted text."""
    return file_extension(filename) in _TEXT_PREVIEW_EXTENSIONS


def segments_to_preview_content(segments: list[ParsedSegment]) -> str:
    """Join parsed segments with position labels for scrollable text preview."""
    parts: list[str] = []
    for segment in segments:
        label = format_position_label(segment.position_meta)
        if label:
            parts.append(f"【{label}】\n{segment.text}")
        else:
            parts.append(segment.text)
    return "\n\n".join(parts)


def extract_document_text_preview(
    document_id: str,
    *,
    document_repo: IDocumentRepository,
    file_store: IFileStore,
    parser: LangchainDocumentParser | None = None,
) -> tuple[DocumentMeta, str]:
    """Return document metadata and previewable plain text."""
    doc, path = resolve_document_raw_path(
        document_id,
        document_repo=document_repo,
        file_store=file_store,
    )
    ext = file_extension(doc.filename)
    if ext in {".md", ".markdown", ".txt"}:
        return doc, path.read_text(encoding="utf-8")

    if ext not in _TEXT_PREVIEW_EXTENSIONS:
        raise ValidationAppError(
            message="不支持预览该文件格式",
            detail=ext or "(无扩展名)",
        )

    document_parser = parser or create_document_parser()
    if not document_parser.supports(doc.filename):
        raise ValidationAppError(
            message="不支持预览该文件格式",
            detail=ext or "(无扩展名)",
        )
    segments = document_parser.parse(str(path))
    if not segments:
        raise ValidationAppError(message="未能提取文档文本", detail=document_id)
    return doc, segments_to_preview_content(segments)
