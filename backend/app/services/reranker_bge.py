"""BGE reranker implementing IReranker (IM06)."""

from __future__ import annotations

import hashlib
import importlib.util
import logging
import struct
from typing import Any, Protocol, runtime_checkable

from app.schemas.types import ScoredChunk

logger = logging.getLogger(__name__)

HF_DEFAULT_RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


def _pair_score_mock(query: str, content: str) -> float:
    """Deterministic relevance score for offline tests."""
    digest = hashlib.sha256(f"{query}\0{content}".encode()).digest()
    raw = struct.unpack(">I", digest[:4])[0]
    return float(raw % 10000) / 10000.0


@runtime_checkable
class _RerankBackend(Protocol):
    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]: ...


class MockRerankBackend:
    """Offline reranker backend (no model download)."""

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        return [_pair_score_mock(query, content) for query, content in pairs]


class CrossEncoderRerankBackend:
    """Loads a cross-encoder reranker via sentence-transformers."""

    def __init__(self, model_path: str, *, model: Any | None = None) -> None:
        if model is None:
            from sentence_transformers import CrossEncoder

            model = CrossEncoder(model_path)
        self._model = model

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        if not pairs:
            return []
        raw = self._model.predict(pairs)
        values = raw.tolist() if hasattr(raw, "tolist") else list(raw)
        return [float(value) for value in values]


def sentence_transformers_available() -> bool:
    """True when optional ``sentence-transformers`` extra is installed."""
    return importlib.util.find_spec("sentence_transformers") is not None


class BgeReranker:
    """IReranker implementation backed by BGE reranker (or mock backend)."""

    def __init__(self, backend: _RerankBackend) -> None:
        self._backend = backend

    def rerank(self, query: str, chunks: list[ScoredChunk]) -> list[ScoredChunk]:
        if not chunks:
            return []
        pairs = [(query, chunk.content) for chunk in chunks]
        scores = self._backend.score_pairs(pairs)
        ranked = sorted(
            zip(chunks, scores, strict=True),
            key=lambda item: item[1],
            reverse=True,
        )
        return [chunk.model_copy(update={"rerank_score": score}) for chunk, score in ranked]


_reranker_singleton: BgeReranker | None = None


def create_bge_reranker(
    *,
    model_path: str,
    use_mock: bool = False,
    backend: _RerankBackend | None = None,
) -> BgeReranker:
    """Build a BgeReranker; reuses singleton unless backend is injected."""
    global _reranker_singleton
    if backend is not None:
        return BgeReranker(backend)
    if _reranker_singleton is not None:
        return _reranker_singleton
    if use_mock or not sentence_transformers_available():
        resolved: _RerankBackend = MockRerankBackend()
        logger.info("BGE reranker using mock backend")
    else:
        resolved = CrossEncoderRerankBackend(model_path)
        logger.info("BGE reranker loaded model=%s", model_path)
    _reranker_singleton = BgeReranker(resolved)
    return _reranker_singleton


def reset_bge_reranker_cache() -> None:
    """Clear reranker singleton (for tests)."""
    global _reranker_singleton
    _reranker_singleton = None
