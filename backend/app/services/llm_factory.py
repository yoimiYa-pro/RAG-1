"""Factory for DeepSeek cloud vs Ollama local LLM (IM25)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from app.config import Settings
from app.interfaces import ILLMClient
from app.services.llm_deepseek import DeepSeekLLMClient
from app.services.llm_ollama import OllamaLLMClient

if TYPE_CHECKING:
    from app.interfaces.metrics_sink import IMetricsSink

logger = logging.getLogger(__name__)

_DEEPSEEK_ALIASES = frozenset({"deepseek", "", "openai", "cloud"})


def _normalize_provider(provider: str) -> str:
    return provider.strip().lower()


def create_llm_client(
    settings: Settings,
    *,
    metrics_sink: IMetricsSink | None = None,
) -> ILLMClient:
    """Create LLM client from settings; default provider is DeepSeek."""
    provider = _normalize_provider(settings.llm_provider)
    if provider == "ollama":
        logger.info("LLM provider=ollama model=%s", settings.ollama_model)
        return OllamaLLMClient(
            base_url=settings.ollama_base_url,
            model_name=settings.ollama_model,
            timeout=settings.llm_timeout_sec,
            max_retries=settings.llm_max_retries,
            metrics_sink=metrics_sink,
        )
    if provider not in _DEEPSEEK_ALIASES:
        logger.warning("Unknown LLM_PROVIDER=%r; using deepseek", settings.llm_provider)
    logger.info("LLM provider=deepseek model=%s", settings.deepseek_model)
    return DeepSeekLLMClient(
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        model_name=settings.deepseek_model,
        timeout=settings.llm_timeout_sec,
        max_retries=settings.llm_max_retries,
        metrics_sink=metrics_sink,
    )
