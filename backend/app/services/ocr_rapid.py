"""RapidOCR-backed PDF OCR (IM12, optional dependency)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import fitz

from app.exceptions import ExternalServiceError
from app.schemas.types import ParsedSegment

if TYPE_CHECKING:
    from app.interfaces.ocr import IOcrEngine


class OcrDependencyMissingError(ExternalServiceError):
    """Raised when OCR is enabled but rapidocr is not installed."""

    def __init__(self) -> None:
        super().__init__(
            message='OCR 已开启但未安装可选依赖，请执行：pip install -e ".[ocr]"',
            detail="rapidocr_onnxruntime",
        )


def _load_rapid_ocr() -> Any:
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:
        raise OcrDependencyMissingError() from exc
    return RapidOCR()


def _page_to_bgr_array(page: fitz.Page, *, scale: float = 2.0) -> Any:
    import numpy as np

    matrix = fitz.Matrix(scale, scale)
    pixmap = page.get_pixmap(matrix=matrix, alpha=False)
    channels = pixmap.n
    array = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height,
        pixmap.width,
        channels,
    )
    if channels == 4:
        return array[:, :, :3]
    return array


class RapidOcrEngine:
    """OCR PDF pages by rendering to images and running RapidOCR."""

    def __init__(self, ocr: Any | None = None) -> None:
        self._ocr = ocr if ocr is not None else _load_rapid_ocr()

    def ocr_pdf(self, file_path: str) -> list[ParsedSegment]:
        document = fitz.open(file_path)
        segments: list[ParsedSegment] = []
        try:
            for page_index in range(document.page_count):
                page = document[page_index]
                image = _page_to_bgr_array(page)
                result, _ = self._ocr(image)
                if not result:
                    continue
                lines = [str(line[1]).strip() for line in result if line and len(line) > 1]
                text = "\n".join(part for part in lines if part)
                if text:
                    segments.append(
                        ParsedSegment(
                            text=text,
                            position_meta={"page": page_index + 1, "ocr": True},
                        ),
                    )
        finally:
            document.close()
        return segments


def create_ocr_engine() -> IOcrEngine | None:
    """Return RapidOCR engine when the optional package is installed."""
    try:
        _load_rapid_ocr()
    except OcrDependencyMissingError:
        return None
    return RapidOcrEngine()
