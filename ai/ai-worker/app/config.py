from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AI_WORKER_", extra="ignore")

    environment: Literal["local", "test", "staging", "production"] = "local"
    instance_id: str = Field(min_length=1, max_length=128)
    management_host: str = "127.0.0.1"
    management_port: int = Field(default=8011, ge=1, le=65535)
    shutdown_timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: str = Field(min_length=1)
    rabbitmq_url: str = Field(min_length=1)
    minio_endpoint: str = Field(min_length=1)
    minio_access_key: str = Field(min_length=1)
    minio_secret_key: str = Field(min_length=1)
    minio_secure: bool = False
    status_callback_url: str = Field(min_length=1)
    callback_secret: str = Field(
        min_length=32,
        validation_alias=AliasChoices("AI_CALLBACK_SECRET", "AI_WORKER_CALLBACK_SECRET"),
    )
    callback_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    retry_limit: int = Field(default=3, ge=0, le=10)
    retry_delay_ms: int = Field(default=5_000, ge=100, le=300_000)
    source_max_bytes: int = Field(default=52_428_800, gt=0)
    pptx_max_uncompressed_bytes: int = Field(default=209_715_200, gt=0)
    pptx_max_entries: int = Field(default=10_000, gt=0)
    chunk_max_chars: int = Field(default=1_200, ge=100, le=10_000)
    embedding_model: str = "BAAI/bge-m3"
    embedding_revision: str = Field(pattern=r"^[0-9a-f]{7,64}$")
    embedding_dimensions: Literal[1024] = 1024
    embedding_device: str = Field(
        default="cuda",
        pattern=r"^(?:cpu|cuda(?::(?:0|[1-9][0-9]*))?)$",
    )
    embedding_batch_size: int = Field(default=4, ge=1, le=64)


@lru_cache
def load_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
