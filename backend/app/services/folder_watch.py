"""Folder watch coordinator: debounce events and call ingest (IM23)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from pathlib import Path

from app.interfaces.folder_watch import FileWatchEvent, IFileEventSource, make_file_event_source
from app.interfaces.folder_watch_processed import IFolderWatchProcessedStore
from app.interfaces.parser import IDocumentParser
from app.orchestrators._async_utils import run_sync
from app.orchestrators.ingestion import IngestionOrchestrator
from app.schemas.types import IngestFile
from app.services.folder_watch_processed import build_processed_key

logger = logging.getLogger(__name__)

_TEMP_SUFFIXES = (".tmp", ".swp", ".partial", ".crdownload")
_IGNORE_NAME_PREFIXES = (".", "~$")


def should_ignore_watch_path(path: Path) -> bool:
    """Skip hidden, office lock, and temp files."""
    name = path.name
    if any(name.startswith(prefix) for prefix in _IGNORE_NAME_PREFIXES):
        return True
    lowered = name.lower()
    return any(lowered.endswith(suffix) for suffix in _TEMP_SUFFIXES)


class FolderWatchService:
    """Debounce filesystem events and ingest supported files."""

    def __init__(
        self,
        *,
        enabled: bool,
        watch_path: str,
        debounce_sec: float,
        ingestion: IngestionOrchestrator,
        parser: IDocumentParser,
        processed_store: IFolderWatchProcessedStore,
        event_source_factory: Callable[[Path, Callable[[FileWatchEvent], None]], IFileEventSource]
        | None = None,
        kb_id: str | None = None,
        tags: list[str] | None = None,
    ) -> None:
        self._enabled = enabled
        self._watch_path = watch_path
        self._debounce_sec = debounce_sec
        self._ingestion = ingestion
        self._parser = parser
        self._processed_store = processed_store
        self._event_source_factory = event_source_factory or make_file_event_source
        self._kb_id = kb_id
        self._tags = tags
        self._source: IFileEventSource | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._debounce_tasks: dict[str, asyncio.Task[None]] = {}

    async def start(self) -> None:
        if not self._enabled:
            return
        if not self._watch_path.strip():
            logger.warning("文件夹监听未启动：未配置 FOLDER_WATCH_PATH")
            return
        watch_dir = await run_sync(
            lambda: Path(self._watch_path).expanduser().resolve(),
        )
        if not await run_sync(watch_dir.is_dir):
            logger.warning("文件夹监听未启动：目录不存在 %s", watch_dir)
            return
        self._loop = asyncio.get_running_loop()

        def _threadsafe_emit(event: FileWatchEvent) -> None:
            if self._loop is None:
                return
            self._loop.call_soon_threadsafe(
                lambda: asyncio.create_task(self.handle_file_event(event))
            )

        self._source = self._event_source_factory(watch_dir, _threadsafe_emit)
        await run_sync(self._source.start)

    async def stop(self) -> None:
        for task in list(self._debounce_tasks.values()):
            task.cancel()
        self._debounce_tasks.clear()
        if self._source is not None:
            await run_sync(self._source.stop)
            self._source = None
        self._loop = None

    async def handle_file_event(self, event: FileWatchEvent) -> None:
        """Schedule debounced ingest for a filesystem event (also used in tests)."""
        if event.event_type not in ("created", "modified"):
            return
        path = Path(event.path)
        if not await run_sync(path.is_file):
            return
        if should_ignore_watch_path(path):
            return
        if not self._parser.supports(path.name):
            return
        key = await run_sync(lambda: path.resolve().as_posix())
        existing = self._debounce_tasks.pop(key, None)
        if existing is not None:
            existing.cancel()
        self._debounce_tasks[key] = asyncio.create_task(self._debounced_ingest(path))

    async def _debounced_ingest(self, path: Path) -> None:
        key = await run_sync(lambda: path.resolve().as_posix())
        try:
            await asyncio.sleep(self._debounce_sec)
            stat = await run_sync(path.stat)
            processed_key = build_processed_key(
                path,
                mtime_ns=stat.st_mtime_ns,
                size=stat.st_size,
            )
            if not self._processed_store.should_ingest(processed_key):
                return
            content = await run_sync(path.read_bytes)
            if not content:
                return
            result = await self._ingestion.ingest(
                IngestFile(
                    content=content,
                    filename=path.name,
                    kb_id=self._kb_id,
                    tags=self._tags,
                )
            )
            if not result.skipped:
                self._processed_store.mark_processed(processed_key)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("文件夹监听入库失败 path=%s", path)
        finally:
            self._debounce_tasks.pop(key, None)


def create_folder_watch_service(
    *,
    enabled: bool,
    watch_path: str,
    debounce_sec: float,
    ingestion: IngestionOrchestrator,
    parser: IDocumentParser,
    processed_store: IFolderWatchProcessedStore,
    kb_id: str | None = None,
    tags: list[str] | None = None,
    event_source_factory: Callable[[Path, Callable[[FileWatchEvent], None]], IFileEventSource]
    | None = None,
) -> FolderWatchService:
    """Factory for folder watch coordinator."""
    return FolderWatchService(
        enabled=enabled,
        watch_path=watch_path,
        debounce_sec=debounce_sec,
        ingestion=ingestion,
        parser=parser,
        processed_store=processed_store,
        event_source_factory=event_source_factory,
        kb_id=kb_id,
        tags=tags,
    )
