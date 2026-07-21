from livekit.agents import AgentServer, JobContext, cli
from redis.asyncio import Redis

from app.adapters.redis_caption_publisher import RedisCaptionPublisher
from app.config import Settings, load_local_env
from app.jobs.entrypoint import run_room_job
from app.stt.providers.stub import StubStreamingEngine
from app.stt.registry import SttEngineRegistry

load_local_env()
settings = Settings.from_env()
server = AgentServer()


def build_engine_registry() -> SttEngineRegistry:
    registry = SttEngineRegistry()
    registry.register("stub", StubStreamingEngine)
    return registry


@server.rtc_session(agent_name=settings.agent_name)
async def entrypoint(context: JobContext) -> None:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        engine = build_engine_registry().create(settings.stt_provider)
        publisher = RedisCaptionPublisher(redis, settings.redis_stream_key)
        await run_room_job(context, engine, publisher)
    finally:
        await redis.aclose()


if __name__ == "__main__":
    settings.validate_agent_server()
    cli.run_app(server)
