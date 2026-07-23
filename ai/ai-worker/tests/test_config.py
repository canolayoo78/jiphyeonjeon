import pytest
from pydantic import ValidationError

from app.config import Settings, load_settings


DATABASE_URL = "postgresql+asyncpg://ai:secret@localhost/liveclass"
MODEL_REVISION = "abcdef123456"


def test_requires_worker_instance_id() -> None:
    with pytest.raises(ValidationError):
        Settings()


def test_rejects_empty_worker_instance_id() -> None:
    with pytest.raises(ValidationError):
        Settings(instance_id="", database_url=DATABASE_URL, embedding_revision=MODEL_REVISION)


def test_rejects_invalid_management_port() -> None:
    with pytest.raises(ValidationError):
        Settings(
            instance_id="worker-1",
            database_url=DATABASE_URL,
            embedding_revision=MODEL_REVISION,
            management_port=0,
        )


def test_bge_m3_storage_dimension_is_fixed() -> None:
    settings = Settings(
        instance_id="worker-1",
        database_url=DATABASE_URL,
        embedding_revision=MODEL_REVISION,
    )

    assert settings.embedding_model == "BAAI/bge-m3"
    assert settings.embedding_dimensions == 1024


def test_rejects_non_bge_m3_storage_dimension() -> None:
    with pytest.raises(ValidationError):
        Settings(
            instance_id="worker-1",
            database_url=DATABASE_URL,
            embedding_revision=MODEL_REVISION,
            embedding_dimensions=768,
        )


def test_rejects_moving_embedding_revision() -> None:
    with pytest.raises(ValidationError):
        Settings(
            instance_id="worker-1",
            database_url=DATABASE_URL,
            embedding_revision="main",
        )


def test_load_settings_fails_when_required_environment_is_missing(monkeypatch) -> None:
    monkeypatch.delenv("AI_WORKER_INSTANCE_ID", raising=False)
    load_settings.cache_clear()

    with pytest.raises(ValidationError):
        load_settings()

    load_settings.cache_clear()
