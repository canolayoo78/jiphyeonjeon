from app.adapters.redis_caption_publisher import _to_stream_fields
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
