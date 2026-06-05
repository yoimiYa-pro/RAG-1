"""Public feature flags for frontend (IM27 and later)."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings
from app.schemas.api import FeatureFlagsResponse

router = APIRouter(prefix="/config", tags=["config"])


@router.get("/features", response_model=FeatureFlagsResponse)
def get_feature_flags() -> FeatureFlagsResponse:
    """Return enabled feature flags (read-only, always available)."""
    settings = get_settings()
    return FeatureFlagsResponse(
        pdf_source_preview_enabled=settings.pdf_source_preview_enabled,
        multi_kb_enabled=settings.multi_kb_enabled,
        scoped_qa_enabled=settings.scoped_qa_enabled,
        url_import_enabled=settings.url_import_enabled,
        folder_watch_enabled=settings.folder_watch_enabled,
        near_duplicate_detection_enabled=settings.near_duplicate_detection_enabled,
        conversation_export_enabled=settings.conversation_export_enabled,
        followup_suggestions_enabled=settings.followup_suggestions_enabled,
        voice_input_enabled=settings.voice_input_enabled,
        tts_enabled=settings.tts_enabled,
        knowledge_graph_enabled=settings.knowledge_graph_enabled,
        multimodal_enabled=settings.multimodal_enabled,
    )
