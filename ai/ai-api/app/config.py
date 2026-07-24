from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.asyncio.connection import parse_url as parse_redis_url


AI_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AI_API_", extra="ignore")

    environment: Literal["local", "test", "staging", "production"] = "local"
    host: str = "127.0.0.1"
    port: int = Field(default=8010, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    internal_token: SecretStr = Field(min_length=32)
    instance_id: str = Field(default="ai-api-1", min_length=1, max_length=128)
    replica_count: Literal[1] = 1
    redis_url: str = Field(default="redis://localhost:6379/0", min_length=1)
    caption_poll_block_ms: int = Field(default=1_000, ge=100, le=10_000)
    caption_batch_size: int = Field(default=100, ge=1, le=1_000)
    caption_context_lookback_ms: int = Field(default=300_000, ge=1, le=3_600_000)
    caption_context_max_events: int = Field(default=1_000, ge=1, le=100_000)
    caption_context_max_bytes: int = Field(default=1_048_576, ge=1_024, le=104_857_600)
    caption_context_max_sessions: int = Field(default=1_000, ge=1, le=100_000)
    redis_reconnect_min_seconds: float = Field(default=0.25, gt=0, le=30)
    redis_reconnect_max_seconds: float = Field(default=5.0, gt=0, le=300)
    redis_connect_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    redis_socket_timeout_seconds: float = Field(default=15.0, gt=0, le=120)
    database_url: str | None = None
    embedding_base_url: str | None = None
    embedding_token: SecretStr | None = None
    embedding_model: str = "BAAI/bge-m3"
    embedding_revision: str = "5617a9f"
    embedding_timeout_seconds: float = Field(default=8.0, gt=0, le=120)
    gms_api_key: SecretStr | None = None
    gms_model: str = Field(default="gpt-4.1", min_length=1, max_length=128)
    gms_max_output_tokens: int = Field(default=1_024, ge=1, le=8_192)
    gms_timeout_seconds: float = Field(default=55.0, gt=0, le=120)

    @field_validator("replica_count", mode="before")
    @classmethod
    def parse_single_replica_from_environment(cls, value: object) -> object:
        # Container environment values are strings. Preserve the Literal[1] invariant while
        # allowing its only valid deployment representation.
        if value == "1":
            return 1
        return value

    @field_validator("gms_api_key", mode="before")
    @classmethod
    def empty_gms_key_is_unset(cls, value: object) -> object:
        if isinstance(value, str):
            if not value.strip():
                return None
            if value != value.strip():
                raise ValueError("GMS API key must not have surrounding whitespace")
        return value

    @model_validator(mode="after")
    def validate_caption_runtime(self) -> Self:
        if self.redis_reconnect_max_seconds < self.redis_reconnect_min_seconds:
            raise ValueError("redis reconnect maximum must be at least the minimum")
        try:
            parsed = urlparse(self.redis_url)
            redis_port = parsed.port
        except ValueError as exc:
            raise ValueError("redis_url is malformed") from exc
        if parsed.scheme not in {"redis", "rediss"} or not parsed.hostname:
            raise ValueError("redis_url must use redis:// or rediss://")
        if redis_port is not None and not 1 <= redis_port <= 65_535:
            raise ValueError("redis_url port is out of range")
        try:
            parse_redis_url(self.redis_url)
        except ValueError as exc:
            raise ValueError("redis_url contains invalid connection options") from exc
        if self.redis_socket_timeout_seconds <= self.caption_poll_block_ms / 1_000:
            raise ValueError("redis socket timeout must exceed caption poll block")
        return self


@lru_cache
def load_settings() -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=AI_ENV_FILE,
        _env_file_encoding="utf-8",
    )
