"""Upload validation interface (IM19)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from fastapi import UploadFile


@runtime_checkable
class IUploadGuard(Protocol):
    """Validate MIME and read uploads with a size cap."""

    async def read_upload(self, file: UploadFile) -> bytes:
        """Return file bytes after MIME whitelist and size checks."""
        ...
