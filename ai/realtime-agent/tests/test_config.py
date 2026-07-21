from pathlib import Path

from app.config import Settings, load_local_env


def test_loads_local_env_without_overriding_deployment_value(
    tmp_path: Path, monkeypatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "STT_AGENT_NAME=from-file\nREDIS_URL=redis://from-file:6379/0\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("STT_AGENT_NAME", "from-process")
    monkeypatch.delenv("REDIS_URL", raising=False)

    assert load_local_env(env_file) == env_file
    settings = Settings.from_env()

    assert settings.agent_name == "from-process"
    assert settings.redis_url == "redis://from-file:6379/0"


def test_uses_ai_env_as_the_single_local_file(tmp_path: Path, monkeypatch) -> None:
    ai_env = tmp_path / ".env"
    ai_env.write_text("REDIS_URL=redis://ai-env:6379/0\n", encoding="utf-8")
    monkeypatch.delenv("REDIS_URL", raising=False)

    assert load_local_env(ai_env) == ai_env
    assert Settings.from_env().redis_url == "redis://ai-env:6379/0"


def test_missing_ai_env_uses_code_defaults(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("REDIS_URL", raising=False)

    assert load_local_env(tmp_path / "missing.env") is None
    assert Settings.from_env().redis_url == "redis://localhost:6379/0"


def test_rejects_missing_livekit_server_credentials(monkeypatch) -> None:
    monkeypatch.setenv("LIVEKIT_URL", "wss://livekit.example")
    monkeypatch.delenv("LIVEKIT_API_KEY", raising=False)
    monkeypatch.delenv("LIVEKIT_API_SECRET", raising=False)

    settings = Settings.from_env()

    import pytest

    with pytest.raises(RuntimeError, match="LIVEKIT_API_KEY, LIVEKIT_API_SECRET"):
        settings.validate_agent_server()
