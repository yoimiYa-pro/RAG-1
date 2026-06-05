"""Optional vision-model integration for multimodal ingest (IM34)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.exceptions import ExternalServiceError

if TYPE_CHECKING:
    from app.interfaces.vision import IVisionDescriber


class VisionDependencyMissingError(ExternalServiceError):
    """Raised when multimodal is enabled but no vision backend is configured."""

    def __init__(self) -> None:
        super().__init__(
            message=(
                "多模态已开启但未配置视觉描述后端。"
                "请设置 MULTIMODAL_VISION_PROVIDER 与 API，或注入 IVisionDescriber。"
            ),
            detail="vision_describer_unavailable",
        )


def create_vision_describer() -> IVisionDescriber | None:
    """Return a vision describer when configured; default skips integration (MVP)."""
    from app.config import get_settings

    settings = get_settings()
    if not settings.multimodal_enabled:
        return None
    provider = settings.multimodal_vision_provider.strip().lower()
    if provider in {"", "none", "skip"}:
        return None
    if provider == "openai_compatible":
        return _try_create_openai_compatible_describer()
    return None


def _try_create_openai_compatible_describer() -> IVisionDescriber | None:
    """Best-effort OpenAI-compatible vision client; returns None when misconfigured."""
    from app.config import get_settings

    settings = get_settings()
    api_key = settings.multimodal_vision_api_key.strip() or settings.deepseek_api_key.strip()
    if not api_key:
        return None
    try:
        from app.services.vision_openai import OpenAiCompatibleVisionDescriber
    except ImportError:
        return None
    return OpenAiCompatibleVisionDescriber(
        api_key=api_key,
        base_url=settings.multimodal_vision_base_url.strip() or settings.deepseek_base_url,
        model=settings.multimodal_vision_model.strip() or settings.deepseek_model,
    )
