from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AI_WORKER_", extra="ignore")

    environment: Literal["local", "test", "staging", "production"] = "local"
    instance_id: str = Field(min_length=1, max_length=128)
    management_host: str = "127.0.0.1"
    management_port: int = Field(default=8011, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: str = Field(min_length=1)
    embedding_model: str = "BAAI/bge-m3"
    embedding_revision: str = Field(pattern=r"^[0-9a-f]{7,64}$")
    embedding_dimensions: Literal[1024] = 1024


@lru_cache
def load_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
