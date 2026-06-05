"""Watchdog-backed filesystem event source (IM23)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from app.interfaces.folder_watch import FileWatchEvent

logger = logging.getLogger(__name__)

class _Handler(FileSystemEventHandler):
    def __init__(self, on_event: Callable[[FileWatchEvent], None]) -> None:
        super().__init__()
        self._on_event = on_event

    def on_created(self, event: FileSystemEvent) -> None:
        self._emit(event, "created")

    def on_modified(self, event: FileSystemEvent) -> None:
        self._emit(event, "modified")

    def on_deleted(self, event: FileSystemEvent) -> None:
        self._emit(event, "deleted")

    def _emit(self, event: FileSystemEvent, event_type: str) -> None:
        if event.is_directory:
            return
        src = getattr(event, "src_path", None)
        if not src:
            return
        self._on_event(FileWatchEvent(path=str(src), event_type=event_type))


class WatchdogFileEventSource:
    """Run ``watchdog`` Observer in a background thread."""

    def __init__(
        self,
        watch_dir: Path,
        on_event: Callable[[FileWatchEvent], None],
    ) -> None:
        self._watch_dir = watch_dir
        self._handler = _Handler(on_event)
        self._observer: Any | None = None

    def start(self) -> None:
        observer = Observer()
        observer.schedule(self._handler, str(self._watch_dir), recursive=False)
        observer.start()
        self._observer = observer
        logger.info("文件夹监听已启动: %s", self._watch_dir)

    def stop(self) -> None:
        if self._observer is None:
            return
        self._observer.stop()
        self._observer.join(timeout=5.0)
        self._observer = None
        logger.info("文件夹监听已停止: %s", self._watch_dir)
