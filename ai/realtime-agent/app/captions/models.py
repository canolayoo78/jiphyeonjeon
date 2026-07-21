from dataclasses import dataclass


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


@dataclass(frozen=True, slots=True)
class CaptionStreamCompleted:
    event_id: str
    session_id: str
    last_sequence: int
    audio_end_ms: int
    reason: str
    contract_version: str = "1"
    type: str = "caption.stream.completed"
