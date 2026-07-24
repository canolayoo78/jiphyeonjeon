import pytest
from pydantic import ValidationError

from app.config import Settings, load_settings


def test_rejects_short_internal_token() -> None:
    with pytest.raises(ValidationError):
        Settings(internal_token="too-short")


def test_rejects_invalid_port() -> None:
    with pytest.raises(ValidationError):
        Settings(internal_token="x" * 32, port=0)


def test_rejects_invalid_caption_redis_settings() -> None:
    with pytest.raises(ValidationError):
        Settings(internal_token="x" * 32, redis_url="http://localhost:6379")

    with pytest.raises(ValidationError):
        Settings(
            internal_token="x" * 32,
            redis_reconnect_min_seconds=2,
            redis_reconnect_max_seconds=1,
        )

    for malformed_url in [
        "redis://[",
        "redis://localhost:not-a-port",
        "redis:///0",
        "redis://localhost/0?db=x",
    ]:
        with pytest.raises(ValidationError):
            Settings(internal_token="x" * 32, redis_url=malformed_url)

    with pytest.raises(ValidationError):
        Settings(
            internal_token="x" * 32,
            caption_poll_block_ms=10_000,
            redis_socket_timeout_seconds=10,
        )

    with pytest.raises(ValidationError):
        Settings(internal_token="x" * 32, replica_count=2)


def test_load_settings_fails_when_required_environment_is_missing(monkeypatch) -> None:
    monkeypatch.delenv("AI_API_INTERNAL_TOKEN", raising=False)
    load_settings.cache_clear()

    with pytest.raises(ValidationError):
        load_settings()

    load_settings.cache_clear()
