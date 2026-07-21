import pytest

from app.adapters.redis_caption_publisher import RedisCaptionPublisher, _to_stream_fields
from app.captions.models import CaptionDelta, CaptionStreamCompleted


def test_delta_uses_camel_case_shared_contract_fields() -> None:
    fields = _to_stream_fields(
        CaptionDelta("event-1", "session-1", "stt-1", 3, 120, " 안녕")
    )

    assert fields == {
        "eventId": "event-1",
        "type": "caption.delta",
        "contractVersion": "1",
        "sessionId": "session-1",
        "sttSessionId": "stt-1",
        "sequence": 3,
        "audioEndMs": 120,
        "delta": " 안녕",
    }


def test_completed_uses_last_sequence_without_provider_fields() -> None:
    fields = _to_stream_fields(
        CaptionStreamCompleted("event-2", "session-1", 3, 120, "SESSION_ENDED")
    )

    assert fields["type"] == "caption.stream.completed"
    assert fields["lastSequence"] == 3
    assert "sttSessionId" not in fields


class FakeRedis:
    def __init__(self, error: BaseException | None = None) -> None:
        self.error = error
        self.calls: list[tuple[str, dict[str, str | int]]] = []

    async def xadd(self, key: str, fields: dict[str, str | int]) -> str:
        self.calls.append((key, fields))
        if self.error is not None:
            raise self.error
        return "1-0"


async def test_publisher_awaits_xadd_with_configured_stream_key() -> None:
    redis = FakeRedis()
    publisher = RedisCaptionPublisher(redis, "captions:test")  # type: ignore[arg-type]
    event = CaptionDelta("event-1", "session-1", "stt-1", 1, 20, "안녕")

    await publisher.publish_delta(event)

    assert redis.calls == [("captions:test", _to_stream_fields(event))]


async def test_publisher_propagates_xadd_failure() -> None:
    redis = FakeRedis(ConnectionError("redis unavailable"))
    publisher = RedisCaptionPublisher(redis)  # type: ignore[arg-type]

    with pytest.raises(ConnectionError, match="redis unavailable"):
        await publisher.publish_completed(
            CaptionStreamCompleted("event-2", "session-1", 0, 0, "SESSION_ENDED")
        )
