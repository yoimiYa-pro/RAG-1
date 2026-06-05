"""IM16 health readiness probes (offline fakes + optional integration)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.config import Settings, reset_settings
from app.dependencies import create_dependencies, reset_container
from app.services.health_readiness import (
    ReadinessProbes,
    ReadinessReport,
    aggregate_status,
    create_default_probes,
    evaluate_readiness,
    probe_database,
    probe_deepseek_api,
    probe_qdrant_store,
)
from app.services.vector_qdrant import QdrantVectorStore


def _probes(
    *,
    qdrant_ok: bool = True,
    db_ok: bool = True,
    deepseek_ok: bool = True,
) -> ReadinessProbes:
    def qdrant() -> None:
        if not qdrant_ok:
            raise ConnectionError("qdrant down")

    def db() -> None:
        if not db_ok:
            raise OSError("db down")

    def deepseek() -> None:
        if not deepseek_ok:
            raise TimeoutError("deepseek down")

    return ReadinessProbes(qdrant=qdrant, db=db, deepseek=deepseek)


@pytest.mark.asyncio
async def test_evaluate_readiness_all_ok() -> None:
    settings = Settings(readiness_enabled=True, deepseek_health_probe=False)
    report = await evaluate_readiness(settings=settings, probes=_probes())
    assert report.status == "ok"
    assert report.checks == {"qdrant": "ok", "deepseek": "skipped", "db": "ok"}


@pytest.mark.asyncio
async def test_evaluate_readiness_degraded_on_qdrant_error() -> None:
    settings = Settings(readiness_enabled=True)
    report = await evaluate_readiness(
        settings=settings,
        probes=_probes(qdrant_ok=False),
    )
    assert report.status == "degraded"
    assert report.checks["qdrant"] == "error"
    assert report.checks["db"] == "ok"


@pytest.mark.asyncio
async def test_evaluate_readiness_degraded_on_db_error() -> None:
    settings = Settings(readiness_enabled=True)
    report = await evaluate_readiness(
        settings=settings,
        probes=_probes(db_ok=False),
    )
    assert report.status == "degraded"
    assert report.checks["db"] == "error"


@pytest.mark.asyncio
async def test_evaluate_readiness_deepseek_probe_when_enabled() -> None:
    settings = Settings(readiness_enabled=True, deepseek_health_probe=True)
    report = await evaluate_readiness(
        settings=settings,
        probes=_probes(deepseek_ok=False),
    )
    assert report.status == "degraded"
    assert report.checks["deepseek"] == "error"


@pytest.mark.asyncio
async def test_evaluate_readiness_disabled_skips_all() -> None:
    settings = Settings(readiness_enabled=False)
    report = await evaluate_readiness(settings=settings, probes=_probes(qdrant_ok=False))
    assert report.status == "ok"
    assert report.checks == {
        "qdrant": "skipped",
        "deepseek": "skipped",
        "db": "skipped",
    }


def test_aggregate_status_ok_and_degraded() -> None:
    assert aggregate_status({"qdrant": "ok", "db": "skipped"}) == "ok"
    assert aggregate_status({"qdrant": "error", "db": "ok"}) == "degraded"


@pytest.mark.asyncio
async def test_health_ready_endpoint_ok(client: AsyncClient) -> None:
    report = ReadinessReport(
        status="ok",
        checks={"qdrant": "ok", "deepseek": "skipped", "db": "ok"},
    )
    with patch("app.main.evaluate_readiness", new=AsyncMock(return_value=report)):
        response = await client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["qdrant"] == "ok"


@pytest.mark.asyncio
async def test_health_ready_endpoint_degraded(client: AsyncClient) -> None:
    report = ReadinessReport(
        status="degraded",
        checks={"qdrant": "error", "deepseek": "skipped", "db": "ok"},
    )
    with patch("app.main.evaluate_readiness", new=AsyncMock(return_value=report)):
        response = await client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["qdrant"] == "error"


@pytest.mark.asyncio
async def test_health_liveness_unchanged(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "services_wired" in body
    assert body["services_wired"]["vector_store"] is True


@pytest.mark.asyncio
async def test_health_ready_disabled_via_env(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("READINESS_ENABLED", "false")
    reset_settings()
    reset_container()
    create_dependencies()
    response = await client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {
        "qdrant": "skipped",
        "deepseek": "skipped",
        "db": "skipped",
    }


@pytest.mark.asyncio
async def test_run_sync_used_for_probes() -> None:
    settings = Settings(readiness_enabled=True)

    async def _run_sync(fn: object, /, *args: object, **kwargs: object) -> object:
        assert callable(fn)
        return fn(*args, **kwargs)

    with patch(
        "app.services.health_readiness.run_sync",
        new=AsyncMock(side_effect=_run_sync),
    ) as mock_run_sync:
        await evaluate_readiness(settings=settings, probes=_probes())
    assert mock_run_sync.await_count >= 2


@pytest.mark.asyncio
async def test_evaluate_readiness_enabled_with_default_probes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("READINESS_ENABLED", "true")
    monkeypatch.setenv("DEEPSEEK_HEALTH_PROBE", "false")
    reset_settings()
    reset_container()
    container = create_dependencies()
    report = await evaluate_readiness()
    assert report.status == "ok"
    assert report.checks["qdrant"] == "ok"
    assert report.checks["db"] == "ok"
    assert report.checks["deepseek"] == "skipped"
    probes = create_default_probes(container, Settings(readiness_enabled=True))
    probe_qdrant_store(container.vector_store)  # type: ignore[arg-type]
    probe_database(Settings())
    assert probes.qdrant is not None


def test_probe_qdrant_store_uses_ping_method() -> None:
    class _Store:
        def ping(self) -> None:
            return

    probe_qdrant_store(_Store())


def test_probe_qdrant_store_qdrant_vector_store() -> None:
    store = QdrantVectorStore(url=":memory:")
    probe_qdrant_store(store)
    store.ping()


def test_probe_qdrant_store_unsupported_raises() -> None:
    with pytest.raises(TypeError, match="does not support"):
        probe_qdrant_store(object())


@pytest.mark.asyncio
async def test_probe_timeout_marks_error() -> None:
    import time

    def slow() -> None:
        time.sleep(2.0)

    settings = Settings(readiness_enabled=True, health_probe_timeout_sec=0.05)
    report = await evaluate_readiness(
        settings=settings,
        probes=ReadinessProbes(qdrant=slow, db=slow, deepseek=slow),
    )
    assert report.status == "degraded"
    assert report.checks["qdrant"] == "error"


def test_probe_deepseek_api_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Response:
        def raise_for_status(self) -> None:
            return

    class _Client:
        def __init__(self, timeout: float) -> None:
            self.timeout = timeout

        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return

        def get(self, url: str, headers: dict[str, str]) -> _Response:
            assert url.endswith("/models")
            return _Response()

    monkeypatch.setattr("app.services.health_readiness.httpx.Client", _Client)
    probe_deepseek_api(Settings(deepseek_api_key="k"), timeout_sec=1.0)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_health_ready_with_real_qdrant(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deep readiness against in-memory Qdrant and local SQLite (no DeepSeek call)."""
    monkeypatch.setenv("READINESS_ENABLED", "true")
    monkeypatch.setenv("DEEPSEEK_HEALTH_PROBE", "false")
    reset_settings()
    reset_container()
    create_dependencies()
    response = await client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["checks"]["qdrant"] == "ok"
    assert body["checks"]["db"] == "ok"
    assert body["checks"]["deepseek"] == "skipped"
    assert body["status"] == "ok"
