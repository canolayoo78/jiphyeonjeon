import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from app.adapters.redis_caption_publisher import _to_stream_fields
from app.captions.models import (
    MAX_CAPTION_INTEGER,
    CaptionDelta,
    CaptionStreamCompleted,
)

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts"
CAPTION_SCHEMA = json.loads(
    (CONTRACTS_DIR / "schemas" / "caption-stream-entry.schema.json").read_text(encoding="utf-8")
)
CAPTION_VALIDATOR = Draft202012Validator(CAPTION_SCHEMA)


def _fixture(name: str) -> dict[str, Any]:
    return json.loads((CONTRACTS_DIR / "fixtures" / name).read_text(encoding="utf-8"))


def test_producer_accepts_18_digit_numeric_fields_and_matches_schema() -> None:
    delta = CaptionDelta(
        "event-1",
        "session-1",
        "stt-1",
        MAX_CAPTION_INTEGER,
        MAX_CAPTION_INTEGER,
        "안녕",
    )
    completed = CaptionStreamCompleted(
        "event-2",
        "session-1",
        MAX_CAPTION_INTEGER,
        MAX_CAPTION_INTEGER,
        "SESSION_ENDED",
    )

    delta_fields = _to_stream_fields(delta)
    completed_fields = _to_stream_fields(completed)
    CAPTION_VALIDATOR.validate(delta_fields)
    CAPTION_VALIDATOR.validate(completed_fields)

    assert delta_fields["sequence"] == "999999999999999999"
    assert delta_fields["audioEndMs"] == "999999999999999999"
    assert completed_fields["lastSequence"] == "999999999999999999"


@pytest.mark.parametrize(
    ("fixture_name", "field_name"),
    [
        ("caption-delta.valid.json", "sequence"),
        ("caption-delta.valid.json", "audioEndMs"),
        ("caption-completed.valid.json", "lastSequence"),
        ("caption-completed.valid.json", "audioEndMs"),
    ],
)
def test_schema_rejects_19_digit_numeric_fields(fixture_name: str, field_name: str) -> None:
    payload = deepcopy(_fixture(fixture_name))
    payload[field_name] = "1000000000000000000"

    with pytest.raises(ValidationError):
        CAPTION_VALIDATOR.validate(payload)


@pytest.mark.parametrize(
    ("event", "error_type"),
    [
        (lambda: CaptionDelta("event-1", "session-1", "stt-1", 10**18, 0, "안녕"), ValueError),
        (lambda: CaptionDelta("event-1", "session-1", "stt-1", 1, 10**18, "안녕"), ValueError),
        (lambda: CaptionStreamCompleted("event-2", "session-1", 10**18, 0, "ENDED"), ValueError),
        (lambda: CaptionStreamCompleted("event-2", "session-1", 0, 10**18, "ENDED"), ValueError),
        (lambda: CaptionDelta("event-1", "session-1", "stt-1", 0, 0, "안녕"), ValueError),
        (lambda: CaptionDelta("event-1", "session-1", "stt-1", 1, -1, "안녕"), ValueError),
        (lambda: CaptionStreamCompleted("event-2", "session-1", -1, 0, "ENDED"), ValueError),
        (lambda: CaptionDelta("event-1", "session-1", "stt-1", True, 0, "안녕"), TypeError),
    ],
)
def test_producer_rejects_numeric_fields_outside_contract(
    event: Any, error_type: type[Exception]
) -> None:
    with pytest.raises(error_type):
        event()
