"""FastAPI application entry and DI wiring."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.router import api_router
from app.api.security import RateLimitMiddleware
from app.api.trace import TraceMiddleware
from app.config import get_settings
from app.dependencies import create_dependencies, get_container
from app.logging_conf import configure_logging, register_exception_handlers
from app.services.health_readiness import evaluate_readiness


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize shared dependencies on startup."""
    import sys

    from app.dependencies import reset_container

    try:
        settings = get_settings()
    except ValueError as exc:
        print(f"启动失败：配置校验未通过 — {exc}", file=sys.stderr)
        raise
    configure_logging(settings.log_level)
    reset_container()
    container = create_dependencies()
    folder_watch = container.folder_watch
    if folder_watch is not None:
        await folder_watch.start()
    try:
        yield
    finally:
        if folder_watch is not None:
            await folder_watch.stop()


app = FastAPI(
    title="Personal Knowledge Base RAG",
    version=__version__,
    lifespan=lifespan,
)

register_exception_handlers(app)

_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TraceMiddleware)
app.add_middleware(RateLimitMiddleware)

app.include_router(api_router)


@app.get("/health")
async def health_check() -> JSONResponse:
    """Health check endpoint for liveness probes."""
    container = get_container()
    return JSONResponse(
        {
            "status": "ok",
            "version": __version__,
            "services_wired": {
                "embedder": container.embedder is not None,
                "vector_store": container.vector_store is not None,
                "llm_client": container.llm_client is not None,
                "document_parser": container.document_parser is not None,
                "document_repo": container.document_repo is not None,
                "session_repo": container.session_repo is not None,
                "file_store": container.file_store is not None,
                "retrieval": container.retrieval is not None,
                "conversation": container.conversation is not None,
                "ingestion": container.ingestion is not None,
                "rag_qa": container.rag_qa is not None,
            },
        }
    )


@app.get("/health/ready")
async def health_ready() -> JSONResponse:
    """Readiness probe: optional deep checks on Qdrant, DB, and DeepSeek."""
    report = await evaluate_readiness()
    return JSONResponse(
        {
            "status": report.status,
            "checks": report.checks,
        }
    )
