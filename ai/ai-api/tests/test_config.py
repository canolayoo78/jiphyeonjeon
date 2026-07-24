import pytest
from pydantic import ValidationError

import app.config as config_module
from app.config import Settings, load_settings


def test_rejects_short_internal_token() -> None:
    with pytest.raises(ValidationError):
        Settings(internal_token="too-short")


def test_rejects_invalid_port() -> None:
    with pytest.raises(ValidationError):
        Settings(internal_token="x" * 32, port=0)


def test_accepts_only_one_replica_from_container_environment(monkeypatch) -> None:
    monkeypatch.setenv("AI_API_REPLICA_COUNT", "1")
    assert Settings(internal_token="x" * 32, _env_file=None).replica_count == 1

    monkeypatch.setenv("AI_API_REPLICA_COUNT", "2")
    with pytest.raises(ValidationError):
        Settings(internal_token="x" * 32, _env_file=None)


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


def test_load_settings_reads_shared_ai_env_and_process_env_wins(monkeypatch, tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"AI_API_INTERNAL_TOKEN={'f' * 32}",
                "AI_API_GMS_API_KEY=file-gms-key",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(config_module, "AI_ENV_FILE", env_file)
    monkeypatch.delenv("AI_API_INTERNAL_TOKEN", raising=False)
    monkeypatch.setenv("AI_API_GMS_API_KEY", "process-gms-key")
    load_settings.cache_clear()

    settings = load_settings()

    assert settings.internal_token.get_secret_value() == "f" * 32
    assert settings.gms_api_key is not None
    assert settings.gms_api_key.get_secret_value() == "process-gms-key"
    assert "process-gms-key" not in repr(settings)
    load_settings.cache_clear()


@pytest.mark.parametrize("blank_key", ["", "   "])
def test_blank_gms_key_is_treated_as_unconfigured(blank_key: str) -> None:
    settings = Settings(internal_token="x" * 32, gms_api_key=blank_key)

    assert settings.gms_api_key is None


def test_rejects_gms_key_with_surrounding_whitespace() -> None:
    with pytest.raises(ValidationError):
        Settings(internal_token="x" * 32, gms_api_key=" key-with-space ")


def test_load_settings_fails_when_required_environment_is_missing(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(config_module, "AI_ENV_FILE", tmp_path / "missing.env")
    monkeypatch.delenv("AI_API_INTERNAL_TOKEN", raising=False)
    load_settings.cache_clear()

    with pytest.raises(ValidationError):
        load_settings()

    load_settings.cache_clear()
