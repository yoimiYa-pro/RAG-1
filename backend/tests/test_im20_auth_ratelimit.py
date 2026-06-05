"""IM20 optional Bearer auth and in-process rate limiting."""

from __future__ import annotations

from collections.abc import AsyncIterator, Generator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.api.security import (
    RateLimitMiddleware,
    is_exempt_path,
    require_auth,
    reset_rate_limit_state,
)
from app.config import Settings, reset_settings
from app.exceptions import UnauthorizedError
from app.main import app

pytest_plugins = ["tests.test_m2_api"]


@pytest.fixture(autouse=True)
def _clear_auth_rate_state() -> Generator[None, None, None]:
    reset_rate_limit_state()
    yield
    reset_rate_limit_state()


@pytest_asyncio.fixture
async def auth_client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_default_auth_disabled_api_accessible(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/api/documents")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_default_rate_limit_disabled(auth_client: AsyncClient) -> None:
    for _ in range(5):
        response = await auth_client.get("/health")
        assert response.status_code == 200


@pytest.mark.asyncio
async def test_auth_enabled_missing_token_returns_401(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_TOKEN", "secret-token")
    reset_settings()

    response = await auth_client.get("/api/documents")
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_auth_enabled_wrong_token_returns_401(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_TOKEN", "secret-token")
    reset_settings()

    response = await auth_client.get(
        "/api/documents",
        headers={"Authorization": "Bearer wrong"},
    )
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_auth_enabled_valid_token_returns_200(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_TOKEN", "secret-token")
    reset_settings()

    response = await auth_client.get(
        "/api/documents",
        headers={"Authorization": "Bearer secret-token"},
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_health_exempt_from_auth(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_TOKEN", "secret-token")
    reset_settings()

    response = await auth_client.get("/health")
    assert response.status_code == 200

    ready = await auth_client.get("/health/ready")
    assert ready.status_code == 200


@pytest.mark.asyncio
async def test_rate_limit_exceeded_returns_429(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
    reset_settings()

    assert (await auth_client.get("/api/documents")).status_code == 200
    assert (await auth_client.get("/api/documents")).status_code == 200
    blocked = await auth_client.get("/api/documents")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"


@pytest.mark.asyncio
async def test_health_exempt_from_rate_limit(
    auth_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "1")
    reset_settings()

    assert (await auth_client.get("/health")).status_code == 200
    assert (await auth_client.get("/health")).status_code == 200
    assert (await auth_client.get("/health/ready")).status_code == 200


def test_require_auth_noop_when_disabled() -> None:
    require_auth(authorization=None)


def test_require_auth_raises_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_TOKEN", "tok")
    reset_settings()
    with pytest.raises(UnauthorizedError):
        require_auth(authorization=None)


def test_settings_auth_defaults() -> None:
    settings = Settings(_env_file=(), config_validation_enabled=False)
    assert settings.auth_enabled is False
    assert settings.auth_token == ""
    assert settings.rate_limit_per_minute == 0


def test_is_exempt_path() -> None:
    assert is_exempt_path("/health") is True
    assert is_exempt_path("/health/ready") is True
    assert is_exempt_path("/api/documents") is False


def test_rate_limit_middleware_registered_on_app() -> None:
    assert any(m.cls is RateLimitMiddleware for m in app.user_middleware)
