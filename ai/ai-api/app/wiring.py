from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.adapters.gms_openai_answer import GmsOpenAIAnswerModel
from app.adapters.redis_caption_consumer import (
    CaptionConsumerState,
    RedisCaptionConsumer,
)
from app.captions import CaptionContextStore, parse_caption_entry
from app.config import Settings
from app.runtime import CaptionConsumer


@dataclass(frozen=True, slots=True)
class CaptionServices:
    store: CaptionContextStore
    consumer: CaptionConsumer
    state: CaptionConsumerState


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
