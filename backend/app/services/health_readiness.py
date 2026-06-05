"""Dependency readiness probes for /health/ready (IM16)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import httpx
from sqlalchemy import text

from app.config import Settings, get_settings
from app.dependencies import AppDependencies, get_container
from app.orchestrators._async_utils import run_sync
from app.repositories.database import create_engine_from_url
from app.services.vector_qdrant import QdrantVectorStore

logger = logging.getLogger(__name__)

CheckStatus = Literal["ok", "error", "skipped"]
ReadinessStatus = Literal["ok", "degraded"]

DEFAULT_PROBE_TIMEOUT_SEC = 3.0


@dataclass(frozen=True)
class ReadinessProbes:
    """Blocking probe callables (run via ``run_sync`` in a thread pool)."""

    qdrant: Callable[[], None]
    db: Callable[[], None]
    deepseek: Callable[[], None]


@dataclass(frozen=True)
class ReadinessReport:
    """Aggregated readiness result for JSON responses."""

    status: ReadinessStatus
    checks: dict[str, CheckStatus]


def probe_qdrant_store(vector_store: object) -> None:
    """Ping Qdrant via ``get_collections()``."""
    if isinstance(vector_store, QdrantVectorStore):
        vector_store.ping()
        return
    ping = getattr(vector_store, "ping", None)
    if callable(ping):
        ping()
        return
    msg = f"vector_store {type(vector_store).__name__} does not support readiness ping"
    raise TypeError(msg)


def probe_database(settings: Settings) -> None:
    """Run ``SELECT 1`` against the configured SQLite database."""
    engine = create_engine_from_url(settings.sqlite_url)
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))


def probe_deepseek_api(settings: Settings, *, timeout_sec: float) -> None:
    """Shallow HTTP probe against the DeepSeek OpenAI-compatible API."""
    base = settings.deepseek_base_url.rstrip("/")
    url = f"{base}/models"
    headers: dict[str, str] = {}
    if settings.deepseek_api_key:
        headers["Authorization"] = f"Bearer {settings.deepseek_api_key}"
    with httpx.Client(timeout=timeout_sec) as client:
        response = client.get(url, headers=headers)
        response.raise_for_status()


def create_default_probes(
    container: AppDependencies,
    settings: Settings,
    *,
    timeout_sec: float = DEFAULT_PROBE_TIMEOUT_SEC,
) -> ReadinessProbes:
    """Build default probes from the DI container and settings."""
    vector_store = container.vector_store
    if vector_store is None:
        msg = "vector_store is not wired"
        raise RuntimeError(msg)

    def qdrant() -> None:
        probe_qdrant_store(vector_store)

    def db() -> None:
        probe_database(settings)

    def deepseek() -> None:
        probe_deepseek_api(settings, timeout_sec=timeout_sec)

    return ReadinessProbes(qdrant=qdrant, db=db, deepseek=deepseek)


async def _run_probe(
    probe: Callable[[], None],
    *,
    timeout_sec: float,
) -> CheckStatus:
    """Execute one blocking probe with timeout; map failures to ``error``."""
    try:
        await asyncio.wait_for(run_sync(probe), timeout=timeout_sec)
    except TimeoutError:
        logger.warning("readiness probe timed out after %.1fs", timeout_sec)
        return "error"
    except Exception:
        logger.warning("readiness probe failed", exc_info=True)
        return "error"
    return "ok"


def aggregate_status(checks: dict[str, CheckStatus]) -> ReadinessStatus:
    """Return ``degraded`` when any check is ``error``."""
    if any(status == "error" for status in checks.values()):
        return "degraded"
    return "ok"


async def evaluate_readiness(
    *,
    settings: Settings | None = None,
    container: AppDependencies | None = None,
    probes: ReadinessProbes | None = None,
) -> ReadinessReport:
    """Run readiness probes concurrently and aggregate results."""
    resolved_settings = settings or get_settings()
    timeout_sec = resolved_settings.health_probe_timeout_sec

    if not resolved_settings.readiness_enabled:
        checks: dict[str, CheckStatus] = {
            "qdrant": "skipped",
            "deepseek": "skipped",
            "db": "skipped",
        }
        return ReadinessReport(status="ok", checks=checks)

    resolved_probes = probes
    if resolved_probes is None:
        resolved_container = container or get_container()
        resolved_probes = create_default_probes(
            resolved_container,
            resolved_settings,
            timeout_sec=timeout_sec,
        )

    deepseek_status: CheckStatus = (
        await _run_probe(resolved_probes.deepseek, timeout_sec=timeout_sec)
        if resolved_settings.deepseek_health_probe
        else "skipped"
    )
    qdrant_status, db_status = await asyncio.gather(
        _run_probe(resolved_probes.qdrant, timeout_sec=timeout_sec),
        _run_probe(resolved_probes.db, timeout_sec=timeout_sec),
    )
    checks = {
        "qdrant": qdrant_status,
        "deepseek": deepseek_status,
        "db": db_status,
    }
    return ReadinessReport(status=aggregate_status(checks), checks=checks)
