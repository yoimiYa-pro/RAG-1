"""DashScope (OpenAI-compatible) cloud embeddings — text-embedding-v4 @ 1024 dims."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any, Protocol, TypeVar, runtime_checkable

from app.exceptions import ExternalServiceError, ValidationAppError
from app.logging_conf import map_external_exception
from app.services.embedding_bge import BGE_DIM, BgeEmbedder

logger = logging.getLogger(__name__)

DEFAULT_DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_DASHSCOPE_MODEL = "text-embedding-v4"
# DashScope text-embedding-v4: batch size must not exceed 10 (API 400 otherwise)
_MAX_BATCH_SIZE = 10
DEFAULT_EMBEDDING_MAX_RETRIES = 3
_RETRY_BASE_DELAY_SEC = 0.5

T = TypeVar("T")

_RETRYABLE_EXCEPTION_NAMES = frozenset(
    {
        "APIConnectionError",
        "APITimeoutError",
        "ConnectError",
        "ConnectTimeout",
        "ReadTimeout",
        "RemoteProtocolError",
        "RateLimitError",
    }
)


@runtime_checkable
class _EmbeddingBackend(Protocol):
    @property
    def dim(self) -> int: ...

    def encode_documents(self, texts: list[str]) -> list[list[float]]: ...

    def encode_query(self, text: str) -> list[float]: ...


def _is_embedding_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
        return True
    if type(exc).__name__ in _RETRYABLE_EXCEPTION_NAMES:
        return True
    status_code = getattr(exc, "status_code", None)
    return status_code == 429


def invoke_with_retry_sync(
    operation: Callable[[], T],
    *,
    max_retries: int = DEFAULT_EMBEDDING_MAX_RETRIES,
) -> T:
    """Run a sync operation with exponential backoff on transient failures (IM03)."""
    last_exc: BaseException | None = None
    for attempt in range(max_retries):
        try:
            return operation()
        except BaseException as exc:
            if not _is_embedding_retryable(exc) or attempt >= max_retries - 1:
                raise
            last_exc = exc
            delay = _RETRY_BASE_DELAY_SEC * (2**attempt)
            logger.warning(
                "DashScope embedding retry attempt=%s delay=%.2fs error=%s",
                attempt + 1,
                delay,
                type(exc).__name__,
            )
            time.sleep(delay)
    if last_exc is not None:
        raise last_exc
    msg = "invoke_with_retry_sync exhausted without result"
    raise RuntimeError(msg)


def _embedding_to_vector(raw: object, *, expected_dim: int) -> list[float]:
    if not isinstance(raw, list):
        msg = f"Expected embedding list, got {type(raw)!r}"
        raise TypeError(msg)
    vector = [float(v) for v in raw]
    if len(vector) != expected_dim:
        raise ExternalServiceError(
            message="嵌入向量维度与配置不一致",
            detail=f"expected={expected_dim}, got={len(vector)}",
        )
    return vector


class DashScopeEmbeddingBackend:
    """Alibaba DashScope embeddings via OpenAI-compatible API."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = DEFAULT_DASHSCOPE_BASE_URL,
        model: str = DEFAULT_DASHSCOPE_MODEL,
        dimensions: int = BGE_DIM,
        client: Any | None = None,
    ) -> None:
        key = api_key.strip()
        if not key:
            raise ValidationAppError(
                message="未配置 DashScope API Key",
                detail="设置环境变量 DASHSCOPE_API_KEY",
            )
        if dimensions != BGE_DIM:
            raise ValidationAppError(
                message="嵌入维度必须为 1024",
                detail=f"EMBEDDING_DIMENSIONS={dimensions}",
            )
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=key, base_url=base_url)
        self._client = client
        self._model = model
        self._dim = dimensions
        logger.info(
            "DashScope embedder ready model=%s dimensions=%s",
            model,
            dimensions,
        )

    @property
    def dim(self) -> int:
        return self._dim

    def _create_embeddings_once(self, inputs: list[str]) -> list[list[float]]:
        response = self._client.embeddings.create(
            model=self._model,
            input=inputs,
            dimensions=self._dim,
            encoding_format="float",
        )
        ordered = sorted(response.data, key=lambda item: item.index)
        if len(ordered) != len(inputs):
            raise ExternalServiceError(
                message="云端嵌入返回数量不匹配",
                detail=f"sent={len(inputs)}, got={len(ordered)}",
            )
        return [_embedding_to_vector(item.embedding, expected_dim=self._dim) for item in ordered]

    def _create_embeddings(self, inputs: list[str]) -> list[list[float]]:
        if not inputs:
            return []
        try:
            return invoke_with_retry_sync(
                lambda: self._create_embeddings_once(inputs),
            )
        except Exception as exc:
            raise map_external_exception(exc) from exc

    def encode_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _MAX_BATCH_SIZE):
            batch = texts[start : start + _MAX_BATCH_SIZE]
            vectors.extend(self._create_embeddings(batch))
        return vectors

    def encode_query(self, text: str) -> list[float]:
        return self._create_embeddings([text])[0]


def create_dashscope_embedder(
    *,
    api_key: str,
    base_url: str = DEFAULT_DASHSCOPE_BASE_URL,
    model: str = DEFAULT_DASHSCOPE_MODEL,
    dimensions: int = BGE_DIM,
    client: Any | None = None,
) -> BgeEmbedder:
    """Build IEmbedder backed by DashScope text-embedding-v4."""
    backend = DashScopeEmbeddingBackend(
        api_key=api_key,
        base_url=base_url,
        model=model,
        dimensions=dimensions,
        client=client,
    )
    return BgeEmbedder(backend)
