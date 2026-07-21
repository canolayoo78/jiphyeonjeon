from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from app.stt.engine import (
    AudioChunk,
    EngineCapabilities,
    EngineCompleted,
    EngineEvent,
    SttStreamContext,
    SttStreamStarted,
    TextDelta,
)


class StubStreamingEngine:
    """Deterministic wiring adapter. It is never reported as real STT."""

    def __init__(self, delta: str = "[stub]") -> None:
        self._delta = delta
        self._queue: asyncio.Queue[EngineEvent] = asyncio.Queue()
        self._started = False
        self._last_audio_end_ms = 0

    @property
    def started(self) -> bool:
        return self._started

    @property
    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(sample_rate=16_000)

    async def start_stream(self, context: SttStreamContext) -> SttStreamStarted:
        if self._started:
            raise RuntimeError("stub stream already started")
        self._started = True
        return SttStreamStarted(f"stub:{context.session_id}:{context.participant_identity}")

    async def push_audio(self, chunk: AudioChunk) -> None:
        if not self._started:
            raise RuntimeError("stub stream is not started")
        self._last_audio_end_ms = chunk.audio_end_ms
        await self._queue.put(TextDelta(self._delta, chunk.audio_end_ms))

    async def events(self) -> AsyncIterator[EngineEvent]:
        while True:
            event = await self._queue.get()
            yield event
            if isinstance(event, EngineCompleted):
                return

    async def finish(self) -> None:
        await self._queue.put(EngineCompleted(self._last_audio_end_ms))

    async def close(self) -> None:
        self._started = False
