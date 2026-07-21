from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from app.captions.models import CaptionDelta, CaptionStreamCompleted
from app.captions.pipeline import CaptionPipeline
from app.stt.engine import (
    AudioChunk,
    EngineCompleted,
    EngineEvent,
    SttStreamContext,
    TextDelta,
)


class ScriptedEngine:
    def __init__(self) -> None:
        self.queue: asyncio.Queue[EngineEvent] = asyncio.Queue()
        self.context: SttStreamContext | None = None
        self.closed = False
        self.last_audio_end_ms = 0

    async def start_stream(self, context: SttStreamContext) -> None:
        self.context = context

    async def push_audio(self, chunk: AudioChunk) -> None:
        self.last_audio_end_ms = chunk.audio_end_ms

    async def emit(self, event: EngineEvent) -> None:
        await self.queue.put(event)

    async def events(self) -> AsyncIterator[EngineEvent]:
        while True:
            event = await self.queue.get()
            yield event
            if isinstance(event, EngineCompleted):
                return

    async def finish(self) -> None:
        await self.emit(EngineCompleted(self.last_audio_end_ms))

    async def close(self) -> None:
        self.closed = True


class RecordingPublisher:
    def __init__(self) -> None:
        self.deltas: list[CaptionDelta] = []
        self.completed: list[CaptionStreamCompleted] = []

    async def publish_delta(self, event: CaptionDelta) -> None:
        self.deltas.append(event)

    async def publish_completed(self, event: CaptionStreamCompleted) -> None:
        self.completed.append(event)


async def test_preserves_append_deltas_and_emits_one_completion() -> None:
    engine = ScriptedEngine()
    publisher = RecordingPublisher()
    ids = iter(["event-1", "event-2", "event-3"])
    pipeline = CaptionPipeline(engine, publisher, event_id_factory=lambda: next(ids))
    await pipeline.start(SttStreamContext("session-1", "instructor:1"))

    await pipeline.push_audio(AudioChunk(b"pcm", 16_000, 1, 100))
    await engine.emit(TextDelta("안녕", 80))
    await engine.emit(TextDelta(" 하세요.", 100))
    completed = await pipeline.finish()

    assert [event.delta for event in publisher.deltas] == ["안녕", " 하세요."]
    assert [event.sequence for event in publisher.deltas] == [1, 2]
    assert all(event.session_id == "session-1" for event in publisher.deltas)
    assert completed.last_sequence == 2
    assert completed.audio_end_ms == 100
    assert publisher.completed == [completed]
    assert engine.closed is True


async def test_drops_only_empty_delta_without_renumbering_gap() -> None:
    engine = ScriptedEngine()
    publisher = RecordingPublisher()
    pipeline = CaptionPipeline(engine, publisher, event_id_factory=lambda: "id")
    await pipeline.start(SttStreamContext("session-1", "instructor:1"))

    await engine.emit(TextDelta("", 10))
    await engine.emit(TextDelta(" ", 20))
    await pipeline.finish()

    assert [event.delta for event in publisher.deltas] == [" "]
    assert [event.sequence for event in publisher.deltas] == [1]


async def test_caption_audio_time_never_regresses() -> None:
    engine = ScriptedEngine()
    publisher = RecordingPublisher()
    pipeline = CaptionPipeline(engine, publisher, event_id_factory=lambda: "id")
    await pipeline.start(SttStreamContext("session-1", "instructor:1"))

    await engine.emit(TextDelta("첫째", 100))
    await engine.emit(TextDelta("둘째", 80))
    await pipeline.finish()

    assert [event.audio_end_ms for event in publisher.deltas] == [100, 100]
