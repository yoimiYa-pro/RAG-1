"""IM30: voice input and TTS feature flags (backend config only)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.config import reset_settings


@pytest.mark.asyncio
async def test_feature_flags_default_voice_tts_off(client: AsyncClient) -> None:
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    body = response.json()
    assert body["voice_input_enabled"] is False
    assert body["tts_enabled"] is False


@pytest.mark.asyncio
async def test_feature_flags_voice_tts_when_enabled(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VOICE_INPUT_ENABLED", "true")
    monkeypatch.setenv("TTS_ENABLED", "true")
    reset_settings()

    response = await client.get("/api/config/features")
    assert response.status_code == 200
    body = response.json()
    assert body["voice_input_enabled"] is True
    assert body["tts_enabled"] is True
