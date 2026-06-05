"""IM23 folder watch auto-ingest tests (offline fakes, no long-running watchdog)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient

from app.config import Settings, reset_settings
from app.interfaces.folder_watch import FileWatchEvent, IFileEventSource
from app.orchestrators.ingestion import create_ingestion_orchestrator
from app.schemas.types import (
    ChunkRecord,
    DocumentMeta,
    IngestFile,
    IngestResult,
    ParsedSegment,
    VectorPoint,
)
from app.services.folder_watch import (
    FolderWatchService,
    create_folder_watch_service,
    should_ignore_watch_path,
)
from app.services.folder_watch_processed import (
    InMemoryFolderWatchProcessedStore,
    JsonFolderWatchProcessedStore,
    build_processed_key,
)


class FakeFileEventSource:
    """Injected event source for tests (no watchdog thread)."""

    def __init__(
        self,
        watch_dir: Path,
        on_event: Callable[[FileWatchEvent], None],
    ) -> None:
        del watch_dir
        self._on_event = on_event
        self.started = False
        self.stopped = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def emit(self, path: str, event_type: str = "created") -> None:
        self._on_event(FileWatchEvent(path=path, event_type=event_type))


class _MemoryDocumentRepository:
    def __init__(self) -> None:
        self._documents: dict[str, DocumentMeta] = {}
        self._chunks: dict[str, list[ChunkRecord]] = {}

    def create_document(self, meta: DocumentMeta) -> str:
        self._documents[meta.id] = meta
        self._chunks.setdefault(meta.id, [])
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None:
        self._documents[document_id].chunk_count = len(chunks)
        self._chunks[document_id] = chunks

    def get_chunk(self, chunk_id: str) -> ChunkRecord | None:
        for chunks in self._chunks.values():
            for chunk in chunks:
                if chunk.id == chunk_id:
                    return chunk
        return None

    def list_documents(self) -> list[DocumentMeta]:
        return list(self._documents.values())

    def get_document(self, document_id: str) -> DocumentMeta | None:
        return self._documents.get(document_id)

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        for doc in self._documents.values():
            if doc.file_hash == file_hash:
                return doc
        return None

    def update_document(self, meta: DocumentMeta) -> None:
        self._documents[meta.id] = meta

    def clear_chunks(self, document_id: str) -> None:
        self._chunks[document_id] = []

    def delete_document(self, document_id: str) -> None:
        self._documents.pop(document_id, None)
        self._chunks.pop(document_id, None)


class _FakeFileStore:
    def save(self, content: bytes, filename: str, document_id: str) -> str:
        return f"/fake/{document_id}/{filename}"

    def get_path(self, document_id: str) -> str:
        return f"/fake/{document_id}/file.txt"

    def delete(self, document_id: str) -> None:
        del document_id


class _FakeParser:
    def supports(self, filename: str) -> bool:
        return filename.endswith(".txt")

    def parse(self, file_path: str) -> list[ParsedSegment]:
        del file_path
        return [
            ParsedSegment(
                text="监听目录自动入库测试正文。" * 20,
                position_meta={"paragraph": 0},
            ),
        ]


class _FakeEmbedder:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        del text
        return [0.1, 0.2, 0.3]


class _FakeVectorStore:
    def __init__(self) -> None:
        self.points: list[VectorPoint] = []

    def upsert(self, points: list[VectorPoint]) -> None:
        self.points.extend(points)

    def delete_by_document(self, document_id: str) -> None:
        self.points = [p for p in self.points if p.payload.get("document_id") != document_id]

    def update_payload_by_document(self, document_id: str, payload: dict[str, Any]) -> None:
        del document_id, payload


class _RecordingIngestion:
    def __init__(self) -> None:
        self.ingested: list[IngestFile] = []

    async def ingest(self, file: IngestFile) -> IngestResult:
        self.ingested.append(file)
        return IngestResult(document_id="doc-1", chunk_count=1, status="indexed")


def _build_orchestrator(repo: _MemoryDocumentRepository) -> Any:
    return create_ingestion_orchestrator(
        document_parser=_FakeParser(),
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        document_repo=repo,
        file_store=_FakeFileStore(),
    )


def _watch_service(
    tmp_path: Path,
    *,
    ingestion: Any,
    processed: InMemoryFolderWatchProcessedStore,
    debounce_sec: float = 0.05,
    enabled: bool = True,
) -> tuple[FolderWatchService, FakeFileEventSource]:
    source_holder: list[FakeFileEventSource] = []

    def factory(watch_dir: Path, on_event: Callable[[FileWatchEvent], None]) -> IFileEventSource:
        source = FakeFileEventSource(watch_dir, on_event)
        source_holder.append(source)
        return source

    service = create_folder_watch_service(
        enabled=enabled,
        watch_path=str(tmp_path),
        debounce_sec=debounce_sec,
        ingestion=ingestion,
        parser=_FakeParser(),
        processed_store=processed,
        event_source_factory=factory,
    )
    fallback = FakeFileEventSource(tmp_path, lambda _e: None)
    return service, source_holder[0] if source_holder else fallback


def test_should_ignore_hidden_and_temp_files() -> None:
    assert should_ignore_watch_path(Path(".hidden.txt")) is True
    assert should_ignore_watch_path(Path("~$doc.docx")) is True
    assert should_ignore_watch_path(Path("notes.tmp")) is True
    assert should_ignore_watch_path(Path("readme.txt")) is False


def test_build_processed_key_includes_mtime_and_size() -> None:
    path = Path("sample.txt")
    key = build_processed_key(path, mtime_ns=100, size=42)
    assert "|100|42" in key
    assert path.resolve().as_posix() in key


def test_json_processed_store_persists_keys(tmp_path: Path) -> None:
    store_path = tmp_path / "processed.json"
    store = JsonFolderWatchProcessedStore(str(store_path))
    assert store.should_ingest("k1") is True
    store.mark_processed("k1")
    assert store.should_ingest("k1") is False
    reloaded = JsonFolderWatchProcessedStore(str(store_path))
    assert reloaded.should_ingest("k1") is False


@pytest.mark.asyncio
async def test_file_event_triggers_ingest(tmp_path: Path) -> None:
    repo = _MemoryDocumentRepository()
    orchestrator = _build_orchestrator(repo)
    processed = InMemoryFolderWatchProcessedStore()
    service, _source = _watch_service(tmp_path, ingestion=orchestrator, processed=processed)

    target = tmp_path / "incoming.txt"
    target.write_bytes(b"auto ingest from folder watch")

    await service.handle_file_event(
        FileWatchEvent(path=str(target), event_type="created"),
    )
    await asyncio.sleep(0.15)

    assert len(repo.list_documents()) == 1
    assert processed.should_ingest(
        build_processed_key(
            target,
            mtime_ns=target.stat().st_mtime_ns,
            size=target.stat().st_size,
        )
    ) is False


@pytest.mark.asyncio
async def test_debounce_coalesces_rapid_events(tmp_path: Path) -> None:
    recorder = _RecordingIngestion()
    processed = InMemoryFolderWatchProcessedStore()
    service, _ = _watch_service(
        tmp_path,
        ingestion=recorder,
        processed=processed,
        debounce_sec=0.1,
    )
    target = tmp_path / "burst.txt"
    target.write_bytes(b"x")

    await service.handle_file_event(FileWatchEvent(path=str(target), event_type="created"))
    await service.handle_file_event(FileWatchEvent(path=str(target), event_type="modified"))
    await asyncio.sleep(0.25)

    assert len(recorder.ingested) == 1


@pytest.mark.asyncio
async def test_unsupported_extension_skipped(tmp_path: Path) -> None:
    recorder = _RecordingIngestion()
    processed = InMemoryFolderWatchProcessedStore()
    service, _ = _watch_service(tmp_path, ingestion=recorder, processed=processed)
    target = tmp_path / "image.png"
    target.write_bytes(b"png")

    await service.handle_file_event(FileWatchEvent(path=str(target), event_type="created"))
    await asyncio.sleep(0.12)

    assert recorder.ingested == []


@pytest.mark.asyncio
async def test_start_disabled_is_noop(tmp_path: Path) -> None:
    repo = _MemoryDocumentRepository()
    orchestrator = _build_orchestrator(repo)
    processed = InMemoryFolderWatchProcessedStore()
    source = FakeFileEventSource(tmp_path, lambda _e: None)
    service = create_folder_watch_service(
        enabled=False,
        watch_path=str(tmp_path),
        debounce_sec=0.05,
        ingestion=orchestrator,
        parser=_FakeParser(),
        processed_store=processed,
        event_source_factory=lambda _d, _e: source,
    )
    await service.start()
    assert source.started is False
    await service.stop()


@pytest.mark.asyncio
async def test_start_with_fake_source_wires_events(tmp_path: Path) -> None:
    repo = _MemoryDocumentRepository()
    orchestrator = _build_orchestrator(repo)
    processed = InMemoryFolderWatchProcessedStore()
    sources: list[FakeFileEventSource] = []

    def factory(watch_dir: Path, on_event: Callable[[FileWatchEvent], None]) -> IFileEventSource:
        src = FakeFileEventSource(watch_dir, on_event)
        sources.append(src)
        return src

    service = create_folder_watch_service(
        enabled=True,
        watch_path=str(tmp_path),
        debounce_sec=0.05,
        ingestion=orchestrator,
        parser=_FakeParser(),
        processed_store=processed,
        event_source_factory=factory,
    )
    await service.start()
    assert sources[0].started is True

    target = tmp_path / "via-source.txt"
    target.write_bytes(b"from fake source")
    sources[0].emit(str(target), "created")
    await asyncio.sleep(0.15)

    assert len(repo.list_documents()) == 1
    await service.stop()
    assert sources[0].stopped is True


@pytest.mark.asyncio
async def test_get_settings_folder_watch_default_off() -> None:
    reset_settings()
    settings = Settings()
    assert settings.folder_watch_enabled is False


def test_watchdog_file_event_source_start_stop(tmp_path: Path) -> None:
    from app.services.folder_watch_source import WatchdogFileEventSource

    received: list[FileWatchEvent] = []
    source = WatchdogFileEventSource(tmp_path, received.append)
    source.start()
    source.stop()
    assert source._observer is None


def test_watchdog_handler_maps_filesystem_events(tmp_path: Path) -> None:
    from watchdog.events import DirCreatedEvent, FileCreatedEvent, FileModifiedEvent

    from app.interfaces.folder_watch import make_file_event_source
    from app.services.folder_watch_source import _Handler

    received: list[FileWatchEvent] = []
    handler = _Handler(received.append)
    file_path = str(tmp_path / "doc.txt")
    handler.on_created(FileCreatedEvent(file_path))
    handler.on_modified(FileModifiedEvent(file_path))
    handler.on_created(DirCreatedEvent(str(tmp_path)))
    assert [e.event_type for e in received] == ["created", "modified"]

    via_factory = make_file_event_source(tmp_path, received.append)
    via_factory.start()
    via_factory.stop()


def test_json_store_corrupt_file_resets(tmp_path: Path) -> None:
    store_path = tmp_path / "processed.json"
    store_path.write_text("{not valid", encoding="utf-8")
    store = JsonFolderWatchProcessedStore(str(store_path))
    assert store.should_ingest("fresh") is True


def test_json_store_mark_processed_idempotent(tmp_path: Path) -> None:
    store = JsonFolderWatchProcessedStore(str(tmp_path / "processed.json"))
    store.mark_processed("dup")
    store.mark_processed("dup")
    assert store.should_ingest("dup") is False


@pytest.mark.asyncio
async def test_start_empty_watch_path_is_noop(tmp_path: Path) -> None:
    repo = _MemoryDocumentRepository()
    orchestrator = _build_orchestrator(repo)
    processed = InMemoryFolderWatchProcessedStore()
    service = create_folder_watch_service(
        enabled=True,
        watch_path="",
        debounce_sec=0.05,
        ingestion=orchestrator,
        parser=_FakeParser(),
        processed_store=processed,
        event_source_factory=lambda d, e: FakeFileEventSource(d, e),
    )
    await service.start()
    await service.stop()


@pytest.mark.asyncio
async def test_start_missing_directory_is_noop(tmp_path: Path) -> None:
    repo = _MemoryDocumentRepository()
    orchestrator = _build_orchestrator(repo)
    processed = InMemoryFolderWatchProcessedStore()
    service = create_folder_watch_service(
        enabled=True,
        watch_path=str(tmp_path / "missing-dir"),
        debounce_sec=0.05,
        ingestion=orchestrator,
        parser=_FakeParser(),
        processed_store=processed,
        event_source_factory=lambda d, e: FakeFileEventSource(d, e),
    )
    await service.start()
    await service.stop()


@pytest.mark.asyncio
async def test_empty_file_not_ingested(tmp_path: Path) -> None:
    recorder = _RecordingIngestion()
    processed = InMemoryFolderWatchProcessedStore()
    service, _ = _watch_service(tmp_path, ingestion=recorder, processed=processed)
    target = tmp_path / "empty.txt"
    target.write_bytes(b"")

    await service.handle_file_event(FileWatchEvent(path=str(target), event_type="created"))
    await asyncio.sleep(0.12)

    assert recorder.ingested == []


@pytest.mark.asyncio
async def test_ingest_exception_does_not_mark_processed(tmp_path: Path) -> None:
    class _FailingIngestion:
        async def ingest(self, file: IngestFile) -> IngestResult:
            del file
            raise RuntimeError("boom")

    processed = InMemoryFolderWatchProcessedStore()
    service, _ = _watch_service(tmp_path, ingestion=_FailingIngestion(), processed=processed)
    target = tmp_path / "fail.txt"
    target.write_bytes(b"data")

    await service.handle_file_event(FileWatchEvent(path=str(target), event_type="created"))
    await asyncio.sleep(0.12)

    key = build_processed_key(
        target,
        mtime_ns=target.stat().st_mtime_ns,
        size=target.stat().st_size,
    )
    assert processed.should_ingest(key) is True


@pytest.mark.asyncio
async def test_features_endpoint_exposes_folder_watch_flag(client: AsyncClient) -> None:
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    body = response.json()
    assert "folder_watch_enabled" in body
    assert body["folder_watch_enabled"] is False
