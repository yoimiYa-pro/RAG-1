"""Request-scoped trace id (IM17): middleware, contextvar, logging filter."""

from __future__ import annotations

import logging
from contextvars import ContextVar
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-Id"

trace_id_var: ContextVar[str] = ContextVar("trace_id", default="-")


class TraceIdFilter(logging.Filter):
    """Inject ``trace_id`` from :data:`trace_id_var` into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = trace_id_var.get()
        return True


class TraceMiddleware(BaseHTTPMiddleware):
    """Read or generate request id, set contextvar, echo in response header."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        tid = request.headers.get(REQUEST_ID_HEADER) or uuid4().hex[:12]
        token = trace_id_var.set(tid)
        try:
            response = await call_next(request)
            response.headers[REQUEST_ID_HEADER] = tid
            return response
        finally:
            trace_id_var.reset(token)
