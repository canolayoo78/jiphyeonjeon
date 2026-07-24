from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings, load_settings
from app.embedding import BgeM3EmbeddingModel


class EmbeddingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str
    revision: str
    texts: list[str] = Field(min_length=1)


class EmbeddingResponse(BaseModel):
    model: str
    revision: str
    dimensions: Literal[1024]
    normalized: Literal[True]
    embeddings: list[list[float]]


def create_app(settings: Settings, embedding: BgeM3EmbeddingModel) -> FastAPI:
    ready = False

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        nonlocal ready
        await embedding.warmup()
        ready = True
        try:
            yield
        finally:
            ready = False

    app = FastAPI(title="LiveClass BGE Runtime", lifespan=lifespan)

    def authenticate(authorization: str | None = Header(default=None)) -> None:
        scheme, separator, token = (authorization or "").partition(" ")
        expected = settings.internal_token.get_secret_value()
        if not (
            separator
            and scheme.lower() == "bearer"
            and secrets.compare_digest(token.encode(), expected.encode())
        ):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)

    @app.get("/healthz")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "bge-runtime"}

    @app.get("/readyz")
    async def readiness() -> dict[str, str]:
        if not ready:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
        return {"status": "ready", "service": "bge-runtime"}

    @app.post("/internal/v1/embeddings", dependencies=[Depends(authenticate)])
    async def create_embeddings(request: EmbeddingRequest) -> EmbeddingResponse:
        if request.model != settings.model or request.revision != settings.revision:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="model mismatch")
        if len(request.texts) > settings.max_batch_size:
            raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE)
        if any(not text.strip() or len(text) > settings.max_text_chars for text in request.texts):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)
        vectors = await embedding.embed(request.texts)
        return EmbeddingResponse(
            model=settings.model,
            revision=settings.revision,
            dimensions=1024,
            normalized=True,
            embeddings=vectors,
        )

    return app


def run() -> None:
    settings = load_settings()
    embedding = BgeM3EmbeddingModel(
        settings.model,
        settings.revision,
        device=settings.device,
        batch_size=settings.batch_size,
    )
    uvicorn.run(create_app(settings, embedding), host=settings.host, port=settings.port)


if __name__ == "__main__":
    run()
