"""M14 logging and error handling tests."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.exceptions import ExternalServiceError, NotFoundError, ValidationAppError
from app.logging_conf import configure_logging, map_external_exception, register_exception_handlers


@pytest.fixture
def error_app() -> FastAPI:
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/not-found")
    async def _not_found() -> None:
        raise NotFoundError("文档不存在")

    @test_app.get("/validation")
    async def _validation() -> None:
        raise ValidationAppError("参数错误", detail="field=x")

    @test_app.get("/boom")
    async def _boom() -> None:
        raise RuntimeError("secret")

    class _Item(BaseModel):
        value: int

    @test_app.post("/validate-body")
    async def _validate_body(item: _Item) -> _Item:
        return item

    return test_app


@pytest_asyncio.fixture
async def error_client(error_app: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=error_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def test_configure_logging_sets_level() -> None:
    configure_logging("DEBUG")
    assert logging.getLogger().level == logging.DEBUG


def test_map_external_exception() -> None:
    err = map_external_exception(ConnectionError("timeout"))
    assert isinstance(err, ExternalServiceError)
    assert err.detail == "ConnectionError"


@pytest.mark.asyncio
async def test_not_found_handler(error_client: AsyncClient) -> None:
    response = await error_client.get("/not-found")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "not_found"
    assert body["message"] == "文档不存在"


@pytest.mark.asyncio
async def test_validation_app_error_handler(error_client: AsyncClient) -> None:
    response = await error_client.get("/validation")
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


@pytest.mark.asyncio
async def test_unhandled_exception_handler(error_client: AsyncClient) -> None:
    response = await error_client.get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == "internal_error"
    assert body["detail"] is None
    assert "secret" not in str(body)


@pytest.mark.asyncio
async def test_request_validation_error_handler(error_client: AsyncClient) -> None:
    response = await error_client.post("/validate-body", json={})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["detail"] is not None
