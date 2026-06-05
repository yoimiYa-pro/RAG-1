"""M12 local file store tests."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from app.config import reset_settings
from app.dependencies import get_container, reset_container
from app.exceptions import NotFoundError
from app.interfaces import IFileStore
from app.storage import LocalFileStore


@pytest.fixture
def store_dir(tmp_path: Path) -> Path:
    return tmp_path / "files"


@pytest.fixture
def file_store(store_dir: Path) -> LocalFileStore:
    return LocalFileStore(store_dir)


def test_save_preserves_extension_and_returns_path(file_store: LocalFileStore) -> None:
    path = file_store.save(b"hello", "report.pdf", "doc-1")
    assert path.endswith("doc-1.pdf")
    assert Path(path).read_bytes() == b"hello"


def test_get_path_returns_saved_file(file_store: LocalFileStore) -> None:
    saved = file_store.save(b"data", "notes.md", "doc-2")
    assert file_store.get_path("doc-2") == saved


def test_delete_removes_file(file_store: LocalFileStore, store_dir: Path) -> None:
    file_store.save(b"x", "a.txt", "doc-3")
    file_store.delete("doc-3")
    assert not list(store_dir.iterdir())
    with pytest.raises(NotFoundError):
        file_store.get_path("doc-3")


def test_delete_missing_is_noop(file_store: LocalFileStore) -> None:
    file_store.delete("missing-id")


def test_get_path_raises_when_missing(file_store: LocalFileStore) -> None:
    with pytest.raises(NotFoundError) as exc_info:
        file_store.get_path("no-such-doc")
    assert exc_info.value.code == "not_found"


def test_save_overwrites_previous_extension(file_store: LocalFileStore) -> None:
    file_store.save(b"pdf", "old.pdf", "doc-4")
    path = file_store.save(b"txt", "new.txt", "doc-4")
    assert path.endswith("doc-4.txt")
    assert file_store.get_path("doc-4") == path
    assert Path(path).read_bytes() == b"txt"


def test_save_without_extension(file_store: LocalFileStore) -> None:
    path = file_store.save(b"raw", "README", "doc-5")
    assert path.endswith("doc-5")
    assert Path(path).read_bytes() == b"raw"
    assert file_store.get_path("doc-5") == path


def test_get_path_picks_latest_when_multiple_extensions(
    file_store: LocalFileStore,
    store_dir: Path,
) -> None:
    older = store_dir / "doc-6.pdf"
    newer = store_dir / "doc-6.txt"
    store_dir.mkdir(parents=True, exist_ok=True)
    older.write_bytes(b"old")
    newer.write_bytes(b"new")
    older.touch()
    time.sleep(0.01)
    newer.touch()
    assert file_store.get_path("doc-6") == str(newer.resolve())


def test_runtime_checkable_protocol(file_store: LocalFileStore) -> None:
    assert isinstance(file_store, IFileStore)


def test_di_wires_file_store(store_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FILE_STORE_DIR", str(store_dir))
    reset_settings()
    reset_container()
    container = get_container()
    assert container.file_store is not None
    path = container.file_store.save(b"wired", "x.pdf", "doc-di")
    assert Path(path).exists()


@pytest.mark.asyncio
async def test_health_reports_file_store_wired(
    client: object,
    store_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from httpx import AsyncClient

    monkeypatch.setenv("FILE_STORE_DIR", str(store_dir))
    reset_settings()
    get_container()

    assert isinstance(client, AsyncClient)
    response = await client.get("/health")
    body = response.json()
    assert body["services_wired"]["file_store"] is True
