from dataclasses import dataclass


MAX_CAPTION_INTEGER = 10**18 - 1


def _validate_caption_integer(value: int, field_name: str, *, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field_name} must be an integer")
    if not minimum <= value <= MAX_CAPTION_INTEGER:
        raise ValueError(f"{field_name} must be between {minimum} and {MAX_CAPTION_INTEGER}")


@dataclass(frozen=True, slots=True)
class CaptionDelta:
    event_id: str
    session_id: str
    stt_session_id: str
    sequence: int
    audio_end_ms: int
    delta: str
    contract_version: str = "1"
    type: str = "caption.delta"

    def __post_init__(self) -> None:
        _validate_caption_integer(self.sequence, "sequence", minimum=1)
        _validate_caption_integer(self.audio_end_ms, "audio_end_ms", minimum=0)


@dataclass(frozen=True, slots=True)
class CaptionStreamCompleted:
    event_id: str
    session_id: str
    last_sequence: int
    audio_end_ms: int
    reason: str
    contract_version: str = "1"
    type: str = "caption.stream.completed"

    def __post_init__(self) -> None:
        _validate_caption_integer(self.last_sequence, "last_sequence", minimum=0)
        _validate_caption_integer(self.audio_end_ms, "audio_end_ms", minimum=0)
