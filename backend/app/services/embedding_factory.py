"""Factory for local BGE vs DashScope cloud embeddings (fixed 1024-dim)."""

from __future__ import annotations

import logging

from app.config import Settings, get_settings
from app.interfaces import IEmbedder
from app.services.embedding_bge import (
    BGE_DIM,
    BgeEmbedder,
    MockBgeBackend,
    create_bge_embedder,
    reset_bge_embedder_cache,
)
from app.services.embedding_dashscope import (
    create_dashscope_embedder,
)

logger = logging.getLogger(__name__)

_embedder_singleton: IEmbedder | None = None


def _normalize_provider(provider: str) -> str:
    return provider.strip().lower()


def create_embedder(
    settings: Settings | None = None,
    *,
    backend: object | None = None,
) -> IEmbedder:
    """Create embedder from settings; reuses singleton unless backend injected."""
    global _embedder_singleton
    if backend is not None:
        return BgeEmbedder(backend)  # type: ignore[arg-type]

    if _embedder_singleton is not None:
        return _embedder_singleton

    cfg = settings or get_settings()
    dimensions = cfg.embedding_dimensions
    if dimensions != BGE_DIM:
        logger.warning(
            "EMBEDDING_DIMENSIONS=%s differs from Qdrant collection dim %s; using %s",
            dimensions,
            BGE_DIM,
            BGE_DIM,
        )
        dimensions = BGE_DIM

    if cfg.bge_use_mock:
        logger.info("Embedding provider=mock (BGE_USE_MOCK=true)")
        _embedder_singleton = BgeEmbedder(MockBgeBackend(dim=dimensions))
        return _embedder_singleton

    provider = _normalize_provider(cfg.embedding_provider)
    if provider in ("dashscope", "cloud", "api", "openai"):
        _embedder_singleton = create_dashscope_embedder(
            api_key=cfg.dashscope_api_key,
            base_url=cfg.dashscope_base_url,
            model=cfg.dashscope_embedding_model,
            dimensions=dimensions,
        )
        logger.info("Embedding provider=dashscope model=%s", cfg.dashscope_embedding_model)
        return _embedder_singleton

    if provider not in ("local", "bge", ""):
        logger.warning("Unknown EMBEDDING_PROVIDER=%r; using local BGE", cfg.embedding_provider)

    _embedder_singleton = create_bge_embedder(
        model_path=cfg.bge_model_path,
        use_mock=False,
        device=cfg.bge_device,
        use_query_instruction=cfg.bge_use_query_instruction,
    )
    logger.info("Embedding provider=local (BGE)")
    return _embedder_singleton


def reset_embedder_cache() -> None:
    """Clear embedder singleton (for tests)."""
    global _embedder_singleton
    _embedder_singleton = None
    reset_bge_embedder_cache()
