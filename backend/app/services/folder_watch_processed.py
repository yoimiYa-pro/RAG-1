"""JSON-backed processed-file ledger (IM23)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def build_processed_key(path: Path, *, mtime_ns: int, size: int) -> str:
    """Stable key for a file snapshot (path + mtime + size)."""
    return f"{path.resolve().as_posix()}|{mtime_ns}|{size}"


class JsonFolderWatchProcessedStore:
    """Persist processed keys as a JSON set on disk."""

    def __init__(self, store_path: str) -> None:
        self._path = Path(store_path)

    def should_ingest(self, key: str) -> bool:
        return key not in self._load_keys()

    def mark_processed(self, key: str) -> None:
        keys = self._load_keys()
        if key in keys:
            return
        keys.add(key)
        self._save_keys(keys)

    def _load_keys(self) -> set[str]:
        if not self._path.is_file():
            return set()
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("无法读取文件夹监听已处理记录，将重建: %s", exc)
            return set()
        if not isinstance(raw, list):
            return set()
        return {str(item) for item in raw}

    def _save_keys(self, keys: set[str]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = sorted(keys)
        self._path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=0),
            encoding="utf-8",
        )


class InMemoryFolderWatchProcessedStore:
    """In-memory processed store for tests."""

    def __init__(self) -> None:
        self._keys: set[str] = set()

    def should_ingest(self, key: str) -> bool:
        return key not in self._keys

    def mark_processed(self, key: str) -> None:
        self._keys.add(key)
