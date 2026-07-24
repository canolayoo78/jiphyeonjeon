import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Response, status

from app.config import Settings, load_settings
from app.logging_config import configure_logging
from app.runtime import CaptionRuntime, RuntimeState
from app.wiring import CaptionServices, build_caption_services

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    runtime: RuntimeState | None = None,
    caption_services: CaptionServices | None = None,
) -> FastAPI:
    resolved_settings = settings or load_settings()
    resolved_runtime = runtime or RuntimeState()
    caption_runtime = (
        CaptionRuntime(
            caption_services.consumer,
            caption_services.state,
            shutdown_timeout_seconds=(resolved_settings.caption_poll_block_ms / 1_000) + 2,
        )
        if caption_services is not None
        else None
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if caption_runtime is not None:
            caption_runtime.start()
        resolved_runtime.ready = True
        logger.info("ai-api ready", extra={"event": "service.ready"})
        try:
            yield
        finally:
            resolved_runtime.ready = False
            if caption_runtime is not None:
                await caption_runtime.stop()
            logger.info("ai-api stopped", extra={"event": "service.stopped"})

    app = FastAPI(title="LiveClass AI API", lifespan=lifespan)

    @app.get("/healthz")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "ai-api"}

    @app.get("/readyz")
    async def readiness(response: Response) -> dict[str, str]:
        if not resolved_runtime.ready:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "not_ready", "service": "ai-api"}
        return {"status": "ready", "service": "ai-api"}

    @app.get("/metrics")
    async def metrics() -> Response:
        values: dict[str, int | float] = {}
        if caption_services is not None:
            values.update(caption_services.state.metrics_snapshot())
            values.update(caption_services.store.metrics_snapshot())
        lines = [f"liveclass_caption_{name} {value}" for name, value in sorted(values.items())]
        body = "\n".join(lines) + ("\n" if lines else "")
        return Response(
            body,
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    app.state.settings = resolved_settings
    app.state.runtime = resolved_runtime
    app.state.caption_runtime = caption_runtime
    app.state.caption_services = caption_services
    return app


def run() -> None:
    settings = load_settings()
    configure_logging("ai-api", settings.log_level)
    uvicorn.run(
        create_app(settings, caption_services=build_caption_services(settings)),
        host=settings.host,
        port=settings.port,
    )


if __name__ == "__main__":
    run()
