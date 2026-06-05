"""Local filesystem implementation of IFileStore (M12)."""

from __future__ import annotations

from pathlib import Path

from app.exceptions import NotFoundError


class LocalFileStore:
    """Store uploaded files under a base directory, keyed by document_id."""

    def __init__(self, base_dir: str | Path) -> None:
        self._base_dir = Path(base_dir)

    def save(self, content: bytes, filename: str, document_id: str) -> str:
        """Write content to disk; returns absolute storage path."""
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._delete_existing(document_id)
        extension = Path(filename).name
        suffix = Path(extension).suffix
        target = self._base_dir / f"{document_id}{suffix}"
        target.write_bytes(content)
        return str(target.resolve())

    def get_path(self, document_id: str) -> str:
        """Return absolute path for a stored document."""
        path = self._find_stored_file(document_id)
        if path is None:
            raise NotFoundError(
                message="文件不存在",
                detail=f"document_id={document_id}",
            )
        return str(path.resolve())

    def delete(self, document_id: str) -> None:
        """Remove stored file(s) for document_id; no-op if missing."""
        path = self._find_stored_file(document_id)
        if path is not None:
            path.unlink()

    def _find_stored_file(self, document_id: str) -> Path | None:
        if not self._base_dir.is_dir():
            return None
        matches = [
            p
            for p in self._base_dir.iterdir()
            if p.is_file() and p.name.startswith(f"{document_id}.")
        ]
        if not matches:
            bare = self._base_dir / document_id
            if bare.is_file():
                return bare
            return None
        if len(matches) == 1:
            return matches[0]
        return max(matches, key=lambda p: p.stat().st_mtime)

    def _delete_existing(self, document_id: str) -> None:
        path = self._find_stored_file(document_id)
        if path is not None:
            path.unlink()
