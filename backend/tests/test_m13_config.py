"""M13 configuration module tests."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest

from app.config import _PROJECT_ROOT, Settings, get_settings, reset_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None, None, None]:
    reset_settings()
    yield
    reset_settings()


def test_settings_loads_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setenv("QDRANT_URL", "http://qdrant:6333")
    monkeypatch.setenv("CHUNK_SIZE", "256")
    reset_settings()
    settings = get_settings()
    assert settings.deepseek_api_key == "test-key"
    assert settings.qdrant_url == "http://qdrant:6333"
    assert settings.chunk_size == 256


def test_settings_defaults() -> None:
    """Defaults without loading repo ``.env`` (isolated from developer overrides)."""
    settings = Settings(_env_file=(), config_validation_enabled=False)
    assert settings.embedding_provider == "dashscope"
    assert settings.deepseek_base_url == "https://api.deepseek.com/v1"
    assert settings.top_k == 5
    assert settings.score_threshold == 0.0
    assert settings.citation_alignment_enabled is False
    assert settings.auth_enabled is False
    assert settings.rate_limit_per_minute == 0
    assert settings.max_context_turns == 10
    assert settings.max_context_tokens == 8000
    assert settings.embedding_batch_size == 32


def test_settings_singleton() -> None:
    a = get_settings()
    b = get_settings()
    assert a is b


def test_loads_repo_root_dotenv_when_cwd_is_backend() -> None:
    """dev.ps1 run uses cwd=backend/; .env lives at repo root."""
    root_env = _PROJECT_ROOT / ".env"
    if not root_env.is_file():
        pytest.skip("repo root .env not present")
    reset_settings()
    settings = get_settings()
    if settings.embedding_provider == "dashscope":
        assert settings.dashscope_api_key.strip(), "DASHSCOPE_API_KEY should load from root .env"
    assert Path(__file__).resolve().parents[2] == _PROJECT_ROOT
