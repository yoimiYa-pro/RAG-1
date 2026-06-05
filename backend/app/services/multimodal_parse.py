"""Multimodal PDF/image parsing helpers (IM34)."""

from __future__ import annotations

from pathlib import Path

import fitz

from app.interfaces.vision import IVisionDescriber
from app.schemas.types import ParsedSegment

IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif"})

_IMAGE_MIME: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def pages_with_text(segments: list[ParsedSegment]) -> set[int]:
    """Collect 1-based page numbers that already have text segments."""
    pages: set[int] = set()
    for segment in segments:
        page = segment.position_meta.get("page")
        if isinstance(page, int) and page > 0:
            pages.add(page)
    return pages


def enrich_pdf_with_visual_descriptions(
    file_path: str,
    segments: list[ParsedSegment],
    *,
    vision_describer: IVisionDescriber,
) -> list[ParsedSegment]:
    """Append vision descriptions for PDF pages without extractable text."""
    text_pages = pages_with_text(segments)
    document = fitz.open(file_path)
    extra: list[ParsedSegment] = []
    try:
        for page_index in range(document.page_count):
            page_number = page_index + 1
            if page_number in text_pages:
                continue
            page = document[page_index]
            pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            description = vision_describer.describe_image_bytes(
                pixmap.tobytes("png"),
                mime_type="image/png",
                hint=f"PDF 第 {page_number} 页",
            )
            if not description.strip():
                continue
            extra.append(
                ParsedSegment(
                    text=f"[页面视觉描述] {description.strip()}",
                    position_meta={
                        "page": page_number,
                        "multimodal": True,
                        "vision": True,
                    },
                ),
            )
    finally:
        document.close()
    return segments + extra


def parse_image_file(
    file_path: str,
    *,
    vision_describer: IVisionDescriber,
) -> list[ParsedSegment]:
    """Parse a standalone image into one retrieval-oriented segment."""
    path = Path(file_path)
    ext = path.suffix.lower()
    mime = _IMAGE_MIME.get(ext, "image/png")
    image_bytes = path.read_bytes()
    description = vision_describer.describe_image_bytes(
        image_bytes,
        mime_type=mime,
        hint=path.name,
    )
    if not description.strip():
        return []
    return [
        ParsedSegment(
            text=f"[图片视觉描述] {description.strip()}",
            position_meta={"multimodal": True, "vision": True, "image": True},
        ),
    ]
