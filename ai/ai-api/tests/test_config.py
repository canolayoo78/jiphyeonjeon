import pytest
from pydantic import ValidationError

from app.config import Settings, load_settings


def test_rejects_short_internal_token() -> None:
    with pytest.raises(ValidationError):
        Settings(internal_token="too-short")


def test_rejects_invalid_port() -> None:
    with pytest.raises(ValidationError):
        Settings(internal_token="x" * 32, port=0)


def test_load_settings_fails_when_required_environment_is_missing(monkeypatch) -> None:
    monkeypatch.delenv("AI_API_INTERNAL_TOKEN", raising=False)
    load_settings.cache_clear()

    with pytest.raises(ValidationError):
        load_settings()

    load_settings.cache_clear()
