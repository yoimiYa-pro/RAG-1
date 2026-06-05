"""Logging and global exception handlers (M14)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.trace import TraceIdFilter
from app.exceptions import AppError, ExternalServiceError
from app.schemas.errors import ErrorResponse

_TRACE_FILTER = TraceIdFilter()

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = logging.getLogger("rag_kb")


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging format and level (includes IM17 trace id)."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] trace=%(trace_id)s %(message)s",
        force=True,
    )
    root = logging.getLogger()
    for handler in root.handlers:
        if _TRACE_FILTER not in handler.filters:
            handler.addFilter(_TRACE_FILTER)


def _error_response(exc: AppError) -> JSONResponse:
    body = ErrorResponse(code=exc.code, message=exc.message, detail=exc.detail)
    return JSONResponse(status_code=exc.status_code, content=body.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    """Register FastAPI handlers for unified error responses."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        logger.warning("AppError code=%s message=%s", exc.code, exc.message)
        return _error_response(exc)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        logger.warning("Request validation failed: %s", exc.errors())
        body = ErrorResponse(
            code="validation_error",
            message="请求参数无效",
            detail=str(exc.errors()),
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(Exception)
    async def handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception")
        body = ErrorResponse(
            code="internal_error",
            message="服务器内部错误，请稍后重试",
            detail=None,
        )
        return JSONResponse(status_code=500, content=body.model_dump())


def map_external_exception(exc: Exception) -> ExternalServiceError:
    """Convert low-level exceptions into user-friendly external service errors."""
    detail = type(exc).__name__
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict) and err.get("message"):
            detail = str(err["message"])[:500]
    return ExternalServiceError(detail=detail)
