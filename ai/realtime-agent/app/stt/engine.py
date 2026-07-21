from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SttStreamContext:
    session_id: str
    participant_identity: str
    language: str = "ko-KR"


@dataclass(frozen=True, slots=True)
class EngineCapabilities:
    sample_rate: int
    num_channels: int = 1
    provider_endpointing: bool = False
    incremental_deltas: bool = True


@dataclass(frozen=True, slots=True)
class SttStreamStarted:
    stt_session_id: str


@dataclass(frozen=True, slots=True)
class AudioChunk:
    pcm: bytes
    sample_rate: int
    num_channels: int
    audio_end_ms: int


@dataclass(frozen=True, slots=True)
class TextDelta:
    text: str
    audio_end_ms: int


@dataclass(frozen=True, slots=True)
class EngineWarning:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class EngineCompleted:
    audio_end_ms: int


EngineEvent = TextDelta | EngineWarning | EngineCompleted


class StreamingSttEngine(Protocol):
    @property
    def capabilities(self) -> EngineCapabilities: ...

    async def start_stream(self, context: SttStreamContext) -> SttStreamStarted: ...

    async def push_audio(self, chunk: AudioChunk) -> None: ...

    def events(self) -> AsyncIterator[EngineEvent]: ...

    async def finish(self) -> None: ...

    async def close(self) -> None: ...
