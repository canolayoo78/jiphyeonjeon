from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.adapters.gms_openai_answer import GmsOpenAIAnswerModel
from app.adapters.pgvector_material_retrieval import PgvectorActiveMaterialRepository
from app.adapters.remote_bge_m3_embedding import RemoteBgeM3QueryEmbedding
from app.adapters.redis_caption_consumer import (
    CaptionConsumerState,
    RedisCaptionConsumer,
)
from app.captions import CaptionContextStore, parse_caption_entry
from app.config import Settings
from app.rag import CombinedEvidenceRetriever, RagAnswerService
from app.retrieval import ActiveMaterialRetrievalService
from app.runtime import CaptionConsumer


@dataclass(frozen=True, slots=True)
class CaptionServices:
    store: CaptionContextStore
    consumer: CaptionConsumer
    state: CaptionConsumerState


@dataclass(slots=True)
class RagServices:
    service: RagAnswerService
    engine: AsyncEngine
    embedding: RemoteBgeM3QueryEmbedding
    answer_model: GmsOpenAIAnswerModel

    async def close(self) -> None:
        await self.embedding.aclose()
        await self.answer_model.aclose()
        await self.engine.dispose()


def build_caption_services(settings: Settings) -> CaptionServices:
    store = CaptionContextStore(
        lookback_ms=settings.caption_context_lookback_ms,
        max_events_per_session=settings.caption_context_max_events,
        max_bytes_per_session=settings.caption_context_max_bytes,
        max_sessions=settings.caption_context_max_sessions,
    )
    state = CaptionConsumerState()

    def handle_entry(fields: Mapping[Any, Any]) -> None:
        store.ingest(parse_caption_entry(fields))

    consumer = RedisCaptionConsumer(
        settings.redis_url,
        settings.instance_id,
        handle_entry,
        state=state,
        batch_size=settings.caption_batch_size,
        block_ms=settings.caption_poll_block_ms,
        reconnect_min_seconds=settings.redis_reconnect_min_seconds,
        reconnect_max_seconds=settings.redis_reconnect_max_seconds,
        socket_connect_timeout_seconds=settings.redis_connect_timeout_seconds,
        socket_timeout_seconds=settings.redis_socket_timeout_seconds,
    )
    return CaptionServices(store=store, consumer=consumer, state=state)


def build_answer_model(settings: Settings) -> GmsOpenAIAnswerModel:
    if settings.gms_api_key is None:
        raise ValueError("AI_API_GMS_API_KEY is required to build the GMS answer model")
    return GmsOpenAIAnswerModel(
        api_key=settings.gms_api_key.get_secret_value(),
        model=settings.gms_model,
        max_output_tokens=settings.gms_max_output_tokens,
        timeout_seconds=settings.gms_timeout_seconds,
    )


def build_rag_services(settings: Settings, captions: CaptionContextStore) -> RagServices:
    if settings.database_url is None:
        raise ValueError("AI_API_DATABASE_URL is required")
    if settings.embedding_base_url is None or settings.embedding_token is None:
        raise ValueError("AI_API embedding runtime settings are required")
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    embedding = RemoteBgeM3QueryEmbedding(
        base_url=settings.embedding_base_url,
        token=settings.embedding_token.get_secret_value(),
        model=settings.embedding_model,
        revision=settings.embedding_revision,
        timeout_seconds=settings.embedding_timeout_seconds,
    )
    answer_model = build_answer_model(settings)
    materials = ActiveMaterialRetrievalService(
        embedding,
        PgvectorActiveMaterialRepository(engine),
    )
    retriever = CombinedEvidenceRetriever(materials, captions)
    service = RagAnswerService(retriever, answer_model)
    return RagServices(service, engine, embedding, answer_model)
