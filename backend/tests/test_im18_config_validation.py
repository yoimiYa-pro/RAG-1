"""IM18 startup configuration validation tests."""

from __future__ import annotations

from collections.abc import Generator

import pytest

from app.config import Settings, get_settings, reset_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None, None, None]:
    reset_settings()
    yield
    reset_settings()


def test_dashscope_without_api_key_raises() -> None:
    with pytest.raises(ValueError, match="DASHSCOPE_API_KEY"):
        Settings(
            _env_file=(),
            embedding_provider="dashscope",
            dashscope_api_key="",
            bge_use_mock=False,
        )


def test_invalid_embedding_dimensions_raises() -> None:
    with pytest.raises(ValueError, match="EMBEDDING_DIMENSIONS"):
        Settings(
            _env_file=(),
            embedding_dimensions=512,
            bge_use_mock=True,
        )


def test_mock_exempts_dashscope_key_requirement() -> None:
    settings = Settings(
        _env_file=(),
        embedding_provider="dashscope",
        dashscope_api_key="",
        bge_use_mock=True,
    )
    assert settings.embedding_provider == "dashscope"


def test_local_provider_without_dashscope_key_ok() -> None:
    settings = Settings(
        _env_file=(),
        embedding_provider="local",
        dashscope_api_key="",
        bge_use_mock=False,
    )
    assert settings.embedding_provider == "local"


def test_valid_dashscope_config_ok() -> None:
    settings = Settings(
        _env_file=(),
        embedding_provider="dashscope",
        dashscope_api_key="sk-test",
        embedding_dimensions=1024,
        bge_use_mock=False,
    )
    assert settings.dashscope_api_key == "sk-test"


def test_config_validation_disabled_skips_checks() -> None:
    settings = Settings(
        _env_file=(),
        config_validation_enabled=False,
        embedding_provider="dashscope",
        dashscope_api_key="",
        embedding_dimensions=512,
        bge_use_mock=False,
    )
    assert settings.embedding_dimensions == 512


def test_custom_expected_dimensions_message() -> None:
    with pytest.raises(ValueError, match="768"):
        Settings(
            _env_file=(),
            expected_embedding_dimensions=768,
            embedding_dimensions=1024,
            bge_use_mock=True,
        )


def test_get_settings_triggers_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EMBEDDING_PROVIDER", "dashscope")
    monkeypatch.setenv("BGE_USE_MOCK", "false")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "1024")
    reset_settings()
    with pytest.raises(ValueError, match="DASHSCOPE_API_KEY"):
        get_settings()


def test_get_settings_passes_with_mock_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "dashscope")
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    reset_settings()
    settings = get_settings()
    assert settings.bge_use_mock is True
