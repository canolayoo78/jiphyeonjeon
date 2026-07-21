import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ENV_FILES = (PROJECT_DIR / ".env", PROJECT_DIR.parent / ".env")


def load_local_env(paths: tuple[Path, ...] = DEFAULT_ENV_FILES) -> Path | None:
    """Load the first local env file without overriding deployment environment variables."""
    for path in paths:
        if path.is_file():
            load_dotenv(path, override=False)
            return path
    return None


@dataclass(frozen=True, slots=True)
class Settings:
    livekit_url: str
    livekit_api_key: str = field(repr=False)
    livekit_api_secret: str = field(repr=False)
    agent_name: str
    stt_provider: str
    redis_url: str
    redis_stream_key: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            livekit_url=os.getenv("LIVEKIT_URL", ""),
            livekit_api_key=os.getenv("LIVEKIT_API_KEY", ""),
            livekit_api_secret=os.getenv("LIVEKIT_API_SECRET", ""),
            agent_name=os.getenv("STT_AGENT_NAME", "liveclass-realtime-stt"),
            stt_provider=os.getenv("STT_ENGINE_PROVIDER", "stub"),
            redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
            redis_stream_key=os.getenv("CAPTION_STREAM_KEY", "ai:captions:live"),
        )

    def validate_agent_server(self) -> None:
        missing = [
            name
            for name, value in (
                ("LIVEKIT_URL", self.livekit_url),
                ("LIVEKIT_API_KEY", self.livekit_api_key),
                ("LIVEKIT_API_SECRET", self.livekit_api_secret),
            )
            if not value.strip()
        ]
        if missing:
            raise RuntimeError(f"missing required agent server settings: {', '.join(missing)}")
