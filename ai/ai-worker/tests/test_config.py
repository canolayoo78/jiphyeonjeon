import pytest
from pydantic import ValidationError

from app.config import Settings, load_settings


DATABASE_URL = "postgresql+asyncpg://ai:secret@localhost/liveclass"
MODEL_REVISION = "abcdef123456"
REQUIRED = {
    "instance_id": "worker-1",
    "database_url": DATABASE_URL,
    "embedding_revision": MODEL_REVISION,
    "rabbitmq_url": "amqp://guest:guest@localhost/",
    "minio_endpoint": "localhost:9000",
    "minio_access_key": "minio",
    "minio_secret_key": "minio-secret",
    "status_callback_url": "http://localhost:8080/internal/v1/ai/jobs/status",
    "AI_CALLBACK_SECRET": "s" * 32,
}


def test_requires_worker_instance_id() -> None:
    with pytest.raises(ValidationError):
        Settings()


def test_rejects_empty_worker_instance_id() -> None:
    with pytest.raises(ValidationError):
        Settings(**{**REQUIRED, "instance_id": ""})


def test_rejects_invalid_management_settings() -> None:
    with pytest.raises(ValidationError):
        Settings(**REQUIRED, management_port=0)
    with pytest.raises(ValidationError):
        Settings(**REQUIRED, shutdown_timeout_seconds=0)
    with pytest.raises(ValidationError):
        Settings(**REQUIRED, shutdown_timeout_seconds=301)


def test_bge_m3_storage_dimension_is_fixed() -> None:
    settings = Settings(**REQUIRED)

    assert settings.embedding_model == "BAAI/bge-m3"
    assert settings.embedding_dimensions == 1024
    assert settings.embedding_device == "cuda"
    assert settings.embedding_batch_size == 4
    assert settings.shutdown_timeout_seconds == 30.0


def test_rejects_non_bge_m3_storage_dimension() -> None:
    with pytest.raises(ValidationError):
        Settings(**REQUIRED, embedding_dimensions=768)


def test_rejects_moving_embedding_revision() -> None:
    with pytest.raises(ValidationError):
        Settings(**{**REQUIRED, "embedding_revision": "main"})


@pytest.mark.parametrize("device", ["gpu", "cuda:-1", "cuda:01", "CUDA"])
def test_rejects_invalid_embedding_device(device: str) -> None:
    with pytest.raises(ValidationError):
        Settings(**REQUIRED, embedding_device=device)


@pytest.mark.parametrize("device", ["cpu", "cuda", "cuda:0", "cuda:12"])
def test_accepts_supported_embedding_device(device: str) -> None:
    assert Settings(**REQUIRED, embedding_device=device).embedding_device == device


def test_rejects_invalid_embedding_batch_size() -> None:
    with pytest.raises(ValidationError):
        Settings(**REQUIRED, embedding_batch_size=0)


def test_load_settings_fails_when_required_environment_is_missing(monkeypatch) -> None:
    monkeypatch.delenv("AI_WORKER_INSTANCE_ID", raising=False)
    load_settings.cache_clear()

    with pytest.raises(ValidationError):
        load_settings()

    load_settings.cache_clear()
