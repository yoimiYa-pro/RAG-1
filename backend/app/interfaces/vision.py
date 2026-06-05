"""Vision / multimodal description interface (IM34)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.types import ParsedSegment


@runtime_checkable
class IVisionDescriber(Protocol):
    """Describe images or PDF pages for retrieval-oriented text injection."""

    def describe_image_bytes(
        self,
        image_bytes: bytes,
        *,
        mime_type: str = "image/png",
        hint: str = "",
    ) -> str:
        """Return a concise Chinese description of image content."""
        ...

    def describe_pdf_pages(self, file_path: str) -> list[ParsedSegment]:
        """Describe visual pages in a PDF (e.g. chart-heavy or textless pages)."""
        ...
