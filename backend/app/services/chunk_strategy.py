"""Chunking strategies for ingestion (IM11)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from app.config import Settings, get_settings
from app.interfaces.chunk_strategy import IChunkStrategy
from app.schemas.types import ParsedSegment

CHINESE_SEPARATORS: list[str] = [
    "\n\n",
    "\n",
    "。",
    "！",
    "？",
    "；",
    "：",
    "，",
    "、",
    " ",
    "",
]

_MARKDOWN_EXTENSIONS = frozenset({".md", ".markdown"})

_MD_HEADERS: list[tuple[str, str]] = [
    ("####", "Header 4"),
    ("###", "Header 3"),
    ("##", "Header 2"),
    ("#", "Header 1"),
]


def _file_extension(filename: str) -> str:
    return Path(filename).suffix.lower()


def _is_markdown_source(filename: str | None) -> bool:
    if not filename:
        return False
    return _file_extension(filename) in _MARKDOWN_EXTENSIONS


def _header_prefix(metadata: dict[str, Any]) -> str:
    """Build a breadcrumb prefix from Markdown header metadata."""
    parts: list[str] = []
    for key in ("Header 1", "Header 2", "Header 3", "Header 4"):
        value = metadata.get(key)
        if value and str(value).strip():
            parts.append(str(value).strip())
    if not parts:
        return ""
    return " > ".join(parts) + "\n\n"


def _recursive_split(
    docs: list[Document],
    *,
    chunk_size: int,
    chunk_overlap: int,
    separators: list[str] | None,
) -> list[Document]:
    kwargs: dict[str, Any] = {
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
        "length_function": len,
    }
    if separators is not None:
        kwargs["separators"] = separators
    splitter = RecursiveCharacterTextSplitter(**kwargs)
    return splitter.split_documents(docs)


def _segments_to_documents(segments: list[ParsedSegment]) -> list[Document]:
    return [
        Document(page_content=segment.text, metadata=dict(segment.position_meta))
        for segment in segments
        if segment.text.strip()
    ]


def _documents_to_segments(docs: list[Document]) -> list[ParsedSegment]:
    return [
        ParsedSegment(text=doc.page_content, position_meta=dict(doc.metadata))
        for doc in docs
        if doc.page_content.strip()
    ]


def _merge_position_meta(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in extra.items():
        if key not in merged or merged[key] in (None, "") or (key == "header_path" and value):
            merged[key] = value
    return merged


class DefaultChunkStrategy:
    """LangChain recursive splitter with default English-oriented separators."""

    def chunk(
        self,
        segments: list[ParsedSegment],
        *,
        chunk_size: int,
        chunk_overlap: int,
        source_filename: str | None = None,
    ) -> list[ParsedSegment]:
        del source_filename
        docs = _segments_to_documents(segments)
        if not docs:
            return []
        split = _recursive_split(
            docs,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=None,
        )
        return _documents_to_segments(split)


class StructureAwareChunkStrategy:
    """Chinese punctuation-aware and Markdown header-aware chunking (IM11)."""

    def __init__(
        self,
        *,
        chinese_chunking_enabled: bool,
        markdown_structure_chunking_enabled: bool,
    ) -> None:
        self._chinese = chinese_chunking_enabled
        self._markdown = markdown_structure_chunking_enabled

    def chunk(
        self,
        segments: list[ParsedSegment],
        *,
        chunk_size: int,
        chunk_overlap: int,
        source_filename: str | None = None,
    ) -> list[ParsedSegment]:
        if not segments:
            return []
        if self._markdown and _is_markdown_source(source_filename):
            return self._chunk_markdown(
                segments,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
        return self._chunk_recursive(
            segments,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

    def _separators(self) -> list[str] | None:
        return CHINESE_SEPARATORS if self._chinese else None

    def _chunk_recursive(
        self,
        segments: list[ParsedSegment],
        *,
        chunk_size: int,
        chunk_overlap: int,
    ) -> list[ParsedSegment]:
        docs = _segments_to_documents(segments)
        if not docs:
            return []
        return _documents_to_segments(
            _recursive_split(
                docs,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                separators=self._separators(),
            ),
        )

    def _chunk_markdown(
        self,
        segments: list[ParsedSegment],
        *,
        chunk_size: int,
        chunk_overlap: int,
    ) -> list[ParsedSegment]:
        base_meta: dict[str, Any] = dict(segments[0].position_meta) if segments else {}
        full_text = "\n\n".join(segment.text for segment in segments if segment.text.strip())
        if not full_text.strip():
            return []

        header_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=_MD_HEADERS,
            strip_headers=True,
        )
        section_docs = header_splitter.split_text(full_text)
        if not section_docs:
            return self._chunk_recursive(
                segments,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )

        prepared: list[Document] = []
        for doc in section_docs:
            prefix = _header_prefix(doc.metadata)
            header_path = prefix.removesuffix("\n\n").strip() if prefix else ""
            content = f"{prefix}{doc.page_content}" if prefix else doc.page_content
            meta = _merge_position_meta(
                base_meta,
                {
                    **doc.metadata,
                    "header_path": header_path,
                },
            )
            prepared.append(Document(page_content=content, metadata=meta))

        return _documents_to_segments(
            _recursive_split(
                prepared,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                separators=self._separators(),
            ),
        )


def create_chunk_strategy(settings: Settings | None = None) -> IChunkStrategy:
    """Factory: default splitter unless IM11 flags are enabled."""
    cfg = settings or get_settings()
    if cfg.chinese_chunking_enabled or cfg.markdown_structure_chunking_enabled:
        return StructureAwareChunkStrategy(
            chinese_chunking_enabled=cfg.chinese_chunking_enabled,
            markdown_structure_chunking_enabled=cfg.markdown_structure_chunking_enabled,
        )
    return DefaultChunkStrategy()


def chunk_ends_at_boundary(text: str, *, chinese: bool = True) -> bool:
    """Return True if text ends at a preferred split boundary (for tests)."""
    stripped = text.rstrip()
    if not stripped:
        return True
    if stripped.endswith("\n"):
        return True
    if chinese and stripped[-1] in "。！？；：，":
        return True
    return len(stripped) <= 1
