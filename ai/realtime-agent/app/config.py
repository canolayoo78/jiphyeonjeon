import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ENV_FILE = PROJECT_DIR.parent / ".env"


def _parse_bool(name: str, default: str = "false") -> bool:
    value = os.getenv(name, default).strip().lower()
    if value in {"1", "true", "yes"}:
        return True
    if value in {"0", "false", "no"}:
        return False
    raise ValueError(f"{name} must be true or false")


def load_local_env(path: Path = DEFAULT_ENV_FILE) -> Path | None:
    """Load the AI-local SSOT without overriding deployment environment variables."""
    if not path.is_file():
        return None
    load_dotenv(path, override=False)
    return path


@dataclass(frozen=True, slots=True)
class Settings:
    livekit_url: str
    livekit_api_key: str = field(repr=False)
    livekit_api_secret: str = field(repr=False)
    agent_name: str
    stt_provider: str
    redis_url: str
    redis_stream_key: str
    session_lease_ttl_seconds: int
    spring_status_callback_enabled: bool
    spring_status_callback_url: str
    spring_status_callback_secret: str = field(repr=False)
    spring_status_callback_timeout_seconds: float
    openai_api_key: str = field(default="", repr=False)
    openai_realtime_model: str = "gpt-realtime-whisper"
    openai_realtime_delay: str = "low"
    asr_model_id: str = "nvidia/nemotron-3.5-asr-streaming-0.6b"
    asr_language: str = "ko-KR"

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
            session_lease_ttl_seconds=int(os.getenv("SESSION_LEASE_TTL_SECONDS", "30")),
            spring_status_callback_enabled=_parse_bool("SPRING_STATUS_CALLBACK_ENABLED"),
            spring_status_callback_url=os.getenv("SPRING_STATUS_CALLBACK_URL", ""),
            spring_status_callback_secret=os.getenv("AI_CALLBACK_SECRET", ""),
            spring_status_callback_timeout_seconds=float(
                os.getenv("SPRING_STATUS_CALLBACK_TIMEOUT_SECONDS", "3")
            ),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            openai_realtime_model=os.getenv(
                "OPENAI_REALTIME_TRANSCRIPTION_MODEL", "gpt-realtime-whisper"
            ),
            openai_realtime_delay=os.getenv("OPENAI_REALTIME_TRANSCRIPTION_DELAY", "low"),
            asr_model_id=os.getenv(
                "ASR_MODEL_ID", "nvidia/nemotron-3.5-asr-streaming-0.6b"
            ),
            asr_language=os.getenv("ASR_LANGUAGE", "ko-KR"),
        )

    def validate_agent_server(self) -> None:
        if self.session_lease_ttl_seconds < 3:
            raise RuntimeError("SESSION_LEASE_TTL_SECONDS must be at least 3")
        if self.spring_status_callback_timeout_seconds <= 0:
            raise RuntimeError("SPRING_STATUS_CALLBACK_TIMEOUT_SECONDS must be positive")
        if self.spring_status_callback_enabled and self.spring_status_callback_secret and len(
            self.spring_status_callback_secret.encode()
        ) < 32:
            raise RuntimeError("AI_CALLBACK_SECRET must be at least 32 bytes")
        callback_missing = [
            name
            for name, value in (
                ("SPRING_STATUS_CALLBACK_URL", self.spring_status_callback_url),
                ("AI_CALLBACK_SECRET", self.spring_status_callback_secret),
            )
            if self.spring_status_callback_enabled and not value.strip()
        ]
        missing = [
            name
            for name, value in (
                ("LIVEKIT_URL", self.livekit_url),
                ("LIVEKIT_API_KEY", self.livekit_api_key),
                ("LIVEKIT_API_SECRET", self.livekit_api_secret),
            )
            if not value.strip()
        ] + callback_missing
        if missing:
            raise RuntimeError(f"missing required agent server settings: {', '.join(missing)}")
