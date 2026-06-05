"""Aggregate API routers under /api prefix (M2)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api import (
    chat,
    config,
    documents,
    eval,
    knowledge_bases,
    knowledge_graph,
    search,
    sessions,
    summarize,
    write,
)
from app.api.security import require_auth

api_router = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])
api_router.include_router(config.router)
api_router.include_router(documents.router)
api_router.include_router(knowledge_bases.router)
api_router.include_router(knowledge_graph.router)
api_router.include_router(sessions.router)
api_router.include_router(chat.router)
api_router.include_router(search.router)
api_router.include_router(summarize.router)
api_router.include_router(write.router)
api_router.include_router(eval.router)
