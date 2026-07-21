from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest

from app.captions.models import CaptionDelta, CaptionStreamCompleted
from app.jobs.entrypoint import run_room_job
from app.stt.engine import AudioChunk
from app.stt.providers.stub import StubStreamingEngine


@dataclass
class FakeRoomRef:
    name: str


class FakeContext:
    def __init__(self) -> None:
        self.job = type(
            "Job",
            (),
            {
                "id": "job-1",
                "room": FakeRoomRef("room-1"),
                "metadata": (
                    '{"contractVersion":"1","sessionId":"session-1","lessonId":20,'
                    '"instructorIdentity":"instructor:1","correlationId":"trace-1"}'
                ),
            },
        )()
        self.room = FakeRoomRef("room-1")
        self.worker_id = "worker-1"
        self.log_context_fields: dict[str, object] = {}


class FakeAudioSource:
    def __init__(self) -> None:
        self.connected = False
        self.closed = False

    async def connect(self) -> None:
        self.connected = True

    async def chunks(self) -> AsyncIterator[AudioChunk]:
        yield AudioChunk(b"pcm", 48_000, 1, 20)
        yield AudioChunk(b"pcm", 48_000, 1, 40)

    async def close(self) -> None:
        self.closed = True


class FailingAudioSource(FakeAudioSource):
    async def connect(self) -> None:
        raise ConnectionError("livekit unavailable")


class RecordingPublisher:
    def __init__(self) -> None:
        self.deltas: list[CaptionDelta] = []
        self.completed: list[CaptionStreamCompleted] = []

    async def publish_delta(self, event: CaptionDelta) -> None:
        self.deltas.append(event)

    async def publish_completed(self, event: CaptionStreamCompleted) -> None:
        self.completed.append(event)


async def test_room_job_wires_metadata_audio_engine_and_caption_contract() -> None:
    context = FakeContext()
    source = FakeAudioSource()
    publisher = RecordingPublisher()

    await run_room_job(
        context,
        StubStreamingEngine("조각"),
        publisher,
        audio_source_factory=lambda _context, _identity: source,
    )

    assert source.connected is True
    assert source.closed is True
    assert [event.delta for event in publisher.deltas] == ["조각", "조각"]
    assert [event.sequence for event in publisher.deltas] == [1, 2]
    assert publisher.completed[0].last_sequence == 2
    assert context.log_context_fields["session_id"] == "session-1"


async def test_room_job_closes_engine_and_source_when_livekit_connect_fails() -> None:
    context = FakeContext()
    source = FailingAudioSource()
    engine = StubStreamingEngine()
    publisher = RecordingPublisher()

    with pytest.raises(ConnectionError, match="livekit unavailable"):
        await run_room_job(
            context,
            engine,
            publisher,
            audio_source_factory=lambda _context, _identity: source,
        )

    assert source.closed is True
    assert engine.started is False
