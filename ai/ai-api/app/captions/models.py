from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


MAX_NUMERIC_STRING_LENGTH = 18

Identifier = Annotated[str, Field(min_length=1, max_length=128)]
SessionId = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:-]{1,128}$")]
PositiveIntegerString = Annotated[
    str,
    Field(pattern=r"^[1-9][0-9]*$", max_length=MAX_NUMERIC_STRING_LENGTH),
]
NonNegativeIntegerString = Annotated[
    str,
    Field(pattern=r"^(0|[1-9][0-9]*)$", max_length=MAX_NUMERIC_STRING_LENGTH),
]


class CaptionDelta(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    eventId: Identifier
    type: Literal["caption.delta"]
    contractVersion: Literal["1"]
    sessionId: SessionId
    sttSessionId: Identifier
    sequence: PositiveIntegerString
    audioEndMs: NonNegativeIntegerString
    delta: str = Field(min_length=1, max_length=10_000)


class CaptionCompleted(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    eventId: Identifier
    type: Literal["caption.stream.completed"]
    contractVersion: Literal["1"]
    sessionId: SessionId
    lastSequence: NonNegativeIntegerString
    audioEndMs: NonNegativeIntegerString
    reason: str = Field(min_length=1, max_length=128)


CaptionEntry = CaptionDelta | CaptionCompleted
_CAPTION_ENTRY_ADAPTER = TypeAdapter(CaptionEntry)


def parse_caption_entry(payload: Mapping[Any, Any]) -> CaptionEntry:
    normalized: dict[str, str] = {}
    for raw_key, raw_value in payload.items():
        key = _decode_redis_string(raw_key)
        if key in normalized:
            raise ValueError("duplicate Redis caption field")
        normalized[key] = _decode_redis_string(raw_value)
    return _CAPTION_ENTRY_ADAPTER.validate_python(normalized)


def _decode_redis_string(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8")
    if isinstance(value, str):
        return value
    raise ValueError("Redis caption fields must be strings")
