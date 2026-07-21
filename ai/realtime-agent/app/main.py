from livekit.agents import AgentServer, JobContext, cli
from redis.asyncio import Redis

from app.adapters.redis_caption_publisher import RedisCaptionPublisher
from app.adapters.redis_session_lease import RedisSessionLease
from app.config import Settings, load_local_env
from app.jobs.entrypoint import run_room_job
from app.stt.providers.stub import StubStreamingEngine
from app.stt.providers.nemotron import NemotronStreamingEngine
from app.stt.providers.openai_realtime import OpenAiRealtimeStreamingEngine
from app.stt.registry import SttEngineRegistry

load_local_env()
settings = Settings.from_env()
server = AgentServer()


def build_engine_registry(settings: Settings) -> SttEngineRegistry:
    registry = SttEngineRegistry()
    registry.register("stub", StubStreamingEngine)
    registry.register(
        "nemotron",
        lambda: NemotronStreamingEngine(settings.asr_model_id, settings.asr_language),
    )
    registry.register(
        "openai-realtime",
        lambda: OpenAiRealtimeStreamingEngine(
            settings.openai_api_key,
            settings.openai_realtime_model,
            delay=settings.openai_realtime_delay,
        ),
    )
    return registry


@server.rtc_session(agent_name=settings.agent_name)
async def entrypoint(context: JobContext) -> None:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        engine = build_engine_registry(settings).create(settings.stt_provider)
        publisher = RedisCaptionPublisher(redis, settings.redis_stream_key)
        await run_room_job(
            context,
            engine,
            publisher,
            session_lease_factory=lambda session_id, owner_id: RedisSessionLease(
                redis,
                session_id,
                owner_id,
                ttl_seconds=settings.session_lease_ttl_seconds,
            ),
        )
    finally:
        await redis.aclose()


if __name__ == "__main__":
    settings.validate_agent_server()
    cli.run_app(server)
