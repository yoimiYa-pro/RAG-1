"""API error response models (M14)."""

from __future__ import annotations

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Unified error body per detailed-design §7.4."""

    code: str
    message: str
    detail: str | None = None
