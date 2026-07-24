from dataclasses import asdict

from redis.asyncio import Redis

from app.captions.models import CaptionDelta, CaptionStreamCompleted


def _to_stream_fields(event: CaptionDelta | CaptionStreamCompleted) -> dict[str, str]:
    values = asdict(event)
    return {
        "eventId": values["event_id"],
        "type": values["type"],
        "contractVersion": values["contract_version"],
        "sessionId": values["session_id"],
        **(
            {
                "sttSessionId": values["stt_session_id"],
                "sequence": str(values["sequence"]),
                "audioEndMs": str(values["audio_end_ms"]),
                "delta": values["delta"],
            }
            if isinstance(event, CaptionDelta)
            else {
                "lastSequence": str(values["last_sequence"]),
                "audioEndMs": str(values["audio_end_ms"]),
                "reason": values["reason"],
            }
        ),
    }


class RedisCaptionPublisher:
    def __init__(self, client: Redis, stream_key: str = "ai:captions:live") -> None:
        self._client = client
        self._stream_key = stream_key

    async def publish_delta(self, event: CaptionDelta) -> None:
        await self._client.xadd(self._stream_key, _to_stream_fields(event))

    async def publish_completed(self, event: CaptionStreamCompleted) -> None:
        await self._client.xadd(self._stream_key, _to_stream_fields(event))
