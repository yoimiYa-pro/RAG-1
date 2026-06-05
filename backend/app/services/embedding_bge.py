"""BGE-M3 embedder implementing IEmbedder (M7)."""

from __future__ import annotations

import hashlib
import importlib.util
import logging
import math
import struct
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

BGE_DIM = 1024
HF_DEFAULT_BGE_MODEL = "BAAI/bge-m3"
DEFAULT_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "

logger = logging.getLogger(__name__)


def _vector_to_list(vector: object) -> list[float]:
    """Normalize sentence-transformers output to ``list[float]``."""
    raw: object = vector.tolist() if hasattr(vector, "tolist") else vector
    if not isinstance(raw, list):
        msg = f"Expected list-like embedding, got {type(raw)!r}"
        raise TypeError(msg)
    return [float(value) for value in raw]


@runtime_checkable
class _EmbeddingBackend(Protocol):
    """Internal encoder used by BgeEmbedder."""

    @property
    def dim(self) -> int: ...

    def encode_documents(self, texts: list[str]) -> list[list[float]]: ...

    def encode_query(self, text: str) -> list[float]: ...


def _digest_to_vector(text: str, dim: int = BGE_DIM) -> list[float]:
    """Deterministic unit-scale vector from text (offline mock / tests)."""
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    values: list[float] = []
    while len(values) < dim:
        for offset in range(0, len(digest) - 3, 4):
            chunk = digest[offset : offset + 4]
            raw = struct.unpack(">i", chunk)[0]
            values.append((raw % 10007) / 5003.0 - 1.0)
            if len(values) >= dim:
                break
        digest = hashlib.sha256(digest).digest()
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0.0:
        return [0.0] * dim
    return [v / norm for v in values]


class MockBgeBackend:
    """Deterministic 1024-dim encoder for offline unit tests."""

    def __init__(self, dim: int = BGE_DIM) -> None:
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def encode_documents(self, texts: list[str]) -> list[list[float]]:
        return [_digest_to_vector(text, self._dim) for text in texts]

    def encode_query(self, text: str) -> list[float]:
        return _digest_to_vector(text, self._dim)


class SentenceTransformerBgeBackend:
    """Loads a local BGE model via sentence-transformers."""

    def __init__(
        self,
        model_path: str,
        *,
        device: str = "cpu",
        model: Any | None = None,
        dim: int = BGE_DIM,
        query_instruction: str = DEFAULT_QUERY_INSTRUCTION,
        use_query_instruction: bool = True,
    ) -> None:
        if model is None:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(model_path, device=device)
        self._device = device
        self._model = model
        self._dim = dim
        self._query_instruction = query_instruction
        self._use_query_instruction = use_query_instruction

    @property
    def dim(self) -> int:
        return self._dim

    def encode_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._model.encode(
            texts,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return [_vector_to_list(row) for row in vectors]

    def encode_query(self, text: str) -> list[float]:
        query = text
        if self._use_query_instruction:
            query = f"{self._query_instruction}{text}"
        vector = self._model.encode(
            query,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return _vector_to_list(vector)


class BgeEmbedder:
    """IEmbedder implementation backed by BGE-M3 (or injectable backend)."""

    def __init__(self, backend: _EmbeddingBackend) -> None:
        self._backend = backend

    @property
    def dim(self) -> int:
        return self._backend.dim

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._backend.encode_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._backend.encode_query(text)

    def embed_sparse(self, text: str) -> dict[int, float]:
        """Lexical sparse weights for hybrid retrieval (BGE-M3 style mock)."""
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        indices = [int.from_bytes(digest[i : i + 2], "big") % 32768 for i in range(0, 16, 2)]
        return {idx: 1.0 + (i * 0.1) for i, idx in enumerate(indices)}


_embedder_singleton: BgeEmbedder | None = None


def sentence_transformers_available() -> bool:
    """True when optional ``sentence-transformers`` extra is installed."""
    return importlib.util.find_spec("sentence_transformers") is not None


def resolve_bge_model_path(model_path: str) -> str:
    """Use local weights when present; otherwise HuggingFace id or fallback download."""
    path = Path(model_path)
    if path.exists():
        return str(path)
    normalized = model_path.replace("\\", "/")
    # Hub id like BAAI/bge-m3 (single slash, not a relative/absolute filesystem path)
    if (
        normalized.count("/") == 1
        and not normalized.startswith((".", "/"))
        and ":" not in normalized
    ):
        return model_path
    logger.warning(
        "BGE model path %r not found; using %s (first run may download ~2GB)",
        model_path,
        HF_DEFAULT_BGE_MODEL,
    )
    return HF_DEFAULT_BGE_MODEL


def resolve_bge_device(requested: str) -> str:
    """Resolve BGE_DEVICE: auto picks cuda when available, else cpu."""
    normalized = requested.strip().lower()
    if normalized in ("", "auto"):
        import torch

        device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info("BGE device auto-selected: %s", device)
        return device
    if normalized == "cpu":
        return "cpu"
    if normalized.startswith("cuda"):
        import torch

        if not torch.cuda.is_available():
            logger.warning(
                "BGE_DEVICE=%r requested but CUDA is unavailable; falling back to cpu",
                requested,
            )
            return "cpu"
        return requested.strip()
    logger.warning("Unknown BGE_DEVICE=%r; using cpu", requested)
    return "cpu"


def create_bge_embedder(
    *,
    model_path: str,
    use_mock: bool = False,
    device: str = "auto",
    use_query_instruction: bool = True,
    query_instruction: str = DEFAULT_QUERY_INSTRUCTION,
    backend: _EmbeddingBackend | None = None,
) -> BgeEmbedder:
    """Build a BgeEmbedder; reuses singleton unless backend is injected."""
    global _embedder_singleton
    if backend is not None:
        return BgeEmbedder(backend)
    if _embedder_singleton is not None:
        return _embedder_singleton
    if use_mock or not sentence_transformers_available():
        resolved: _EmbeddingBackend = MockBgeBackend()
    else:
        resolved_device = resolve_bge_device(device)
        resolved = SentenceTransformerBgeBackend(
            resolve_bge_model_path(model_path),
            device=resolved_device,
            query_instruction=query_instruction,
            use_query_instruction=use_query_instruction,
        )
        logger.info("BGE embedder loaded on device=%s", resolved_device)
    _embedder_singleton = BgeEmbedder(resolved)
    return _embedder_singleton


def reset_bge_embedder_cache() -> None:
    """Clear embedder singleton (for tests)."""
    global _embedder_singleton
    _embedder_singleton = None
