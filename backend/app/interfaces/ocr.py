"""OCR engine interface (IM12)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import ParsedSegment


@runtime_checkable
class IOcrEngine(Protocol):
    """Recognize text from scanned PDF pages."""

    def ocr_pdf(self, file_path: str) -> list[ParsedSegment]:
        """Run OCR on every page of a PDF file."""
        ...
