"""Folder watch abstractions (IM23)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class FileWatchEvent:
    """Filesystem notification for a single path."""

    path: str
    event_type: str  # created | modified | deleted


class IFileEventSource(Protocol):
    """Blocking filesystem event source (watchdog or test fake)."""

    def start(self) -> None:
        """Begin observing; may block until ``stop``."""
        ...

    def stop(self) -> None:
        """Stop observing and release resources."""
        ...


def make_file_event_source(
    watch_dir: Path,
    on_event: Callable[[FileWatchEvent], None],
) -> IFileEventSource:
    """Build default watchdog-backed event source (imported lazily)."""
    from app.services.folder_watch_source import WatchdogFileEventSource

    return WatchdogFileEventSource(watch_dir, on_event)
