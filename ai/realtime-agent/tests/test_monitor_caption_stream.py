import json

from scripts.monitor_caption_stream import format_entry


def test_formats_delta_as_append_text_without_refinement() -> None:
    assert format_entry(
        "1-0",
        {"type": "caption.delta", "sessionId": "session-1", "delta": " 안녕"},
        raw=False,
    ) == " 안녕"


def test_formats_raw_entry_as_readable_json() -> None:
    output = format_entry(
        "1-0",
        {"type": "caption.delta", "sessionId": "session-1", "delta": " 외"},
        raw=True,
    )
    assert output is not None
    assert json.loads(output) == {
        "redisId": "1-0",
        "type": "caption.delta",
        "sessionId": "session-1",
        "delta": " 외",
    }


def test_formats_completion_boundary() -> None:
    output = format_entry(
        "2-0",
        {
            "type": "caption.stream.completed",
            "sessionId": "session-1",
            "lastSequence": "3",
            "reason": "SESSION_ENDED",
        },
        raw=False,
    )
    assert output == "\n\n[completed session=session-1 sequence=3 reason=SESSION_ENDED]"
