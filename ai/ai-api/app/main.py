import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request, Response, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import RAG_STREAM_PATH, create_rag_router
from app.config import Settings, load_settings
from app.logging_config import configure_logging
from app.rag import RagAnswerService
from app.runtime import CaptionRuntime, RuntimeState
from app.wiring import CaptionServices, RagServices, build_caption_services, build_rag_services

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    runtime: RuntimeState | None = None,
    caption_services: CaptionServices | None = None,
    rag_service: RagAnswerService | None = None,
    rag_services: RagServices | None = None,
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
            if rag_services is not None:
                await rag_services.close()
            logger.info("ai-api stopped", extra={"event": "service.stopped"})

    app = FastAPI(title="LiveClass AI API", lifespan=lifespan)
    app.include_router(
        create_rag_router(
            rag_service,
            internal_token=resolved_settings.internal_token.get_secret_value(),
        )
    )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> Response:
        if request.url.path == RAG_STREAM_PATH:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "invalid RAG request"},
            )
        return await request_validation_exception_handler(request, exc)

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
    app.state.rag_service = rag_service
    return app


def run() -> None:
    settings = load_settings()
    configure_logging("ai-api", settings.log_level)
    caption_services = build_caption_services(settings)
    rag_services = build_rag_services(settings, caption_services.store)
    uvicorn.run(
        create_app(
            settings,
            caption_services=caption_services,
            rag_service=rag_services.service,
            rag_services=rag_services,
        ),
        host=settings.host,
        port=settings.port,
    )


if __name__ == "__main__":
    run()
