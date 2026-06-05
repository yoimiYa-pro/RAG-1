"""PDF text-layer extraction and scanned-PDF detection (IM12, IM34)."""

from __future__ import annotations

import fitz

from app.exceptions import ScannedPdfError
from app.interfaces.ocr import IOcrEngine
from app.interfaces.vision import IVisionDescriber
from app.schemas.types import ParsedSegment
from app.services.multimodal_parse import enrich_pdf_with_visual_descriptions


def extract_pdf_text_segments(file_path: str) -> list[ParsedSegment]:
    """Extract text from PDF pages that have a text layer."""
    document = fitz.open(file_path)
    segments: list[ParsedSegment] = []
    try:
        for page_index in range(document.page_count):
            page = document[page_index]
            text = page.get_text().strip()
            if text:
                segments.append(
                    ParsedSegment(
                        text=text,
                        position_meta={"page": page_index + 1},
                    ),
                )
    finally:
        document.close()
    return segments


def pdf_has_extractable_text(file_path: str) -> bool:
    """Return True when at least one page yields non-empty text."""
    return bool(extract_pdf_text_segments(file_path))


def parse_pdf_with_optional_ocr(
    file_path: str,
    *,
    ocr_enabled: bool,
    ocr_engine: IOcrEngine | None,
    multimodal_enabled: bool = False,
    vision_describer: IVisionDescriber | None = None,
) -> list[ParsedSegment]:
    """Parse PDF via text layer; optional OCR (IM12) and vision enrichment (IM34)."""
    segments = extract_pdf_text_segments(file_path)
    if not segments:
        if ocr_enabled:
            if ocr_engine is None:
                from app.services.ocr_rapid import OcrDependencyMissingError

                raise OcrDependencyMissingError()
            segments = ocr_engine.ocr_pdf(file_path)
            if not segments and not multimodal_enabled:
                raise ScannedPdfError(
                    detail="ocr_produced_no_text",
                    message="OCR 未能从该 PDF 识别出有效文字，请确认文件为可识别的扫描件。",
                )
        elif not multimodal_enabled:
            raise ScannedPdfError(detail=file_path)
        else:
            segments = []

    if multimodal_enabled:
        if vision_describer is None:
            from app.services.vision_llm import VisionDependencyMissingError

            raise VisionDependencyMissingError()
        segments = enrich_pdf_with_visual_descriptions(
            file_path,
            segments,
            vision_describer=vision_describer,
        )
        if not segments:
            raise ScannedPdfError(
                detail="multimodal_produced_no_text",
                message="未能从该 PDF 提取文本或生成视觉描述，请检查文件或视觉模型配置。",
            )
    elif not segments:
        raise ScannedPdfError(detail=file_path)

    return segments
