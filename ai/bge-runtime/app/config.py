from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BGE_RUNTIME_", extra="ignore")

    host: str = "0.0.0.0"
    port: int = Field(default=8020, ge=1, le=65535)
    internal_token: SecretStr = Field(min_length=32)
    model: str = "BAAI/bge-m3"
    revision: str = "5617a9f"
    device: str = "cuda"
    batch_size: int = Field(default=4, ge=1, le=32)
    max_batch_size: int = Field(default=16, ge=1, le=64)
    max_text_chars: int = Field(default=20_000, ge=1, le=100_000)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


@lru_cache
def load_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
