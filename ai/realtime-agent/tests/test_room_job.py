from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest

from app.captions.models import CaptionDelta, CaptionStreamCompleted
from app.jobs.entrypoint import DuplicateSessionJobError, run_room_job
from app.jobs.lifecycle import LiveAgentError, LiveAgentState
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
                    '{"contractVersion":"1","sessionId":"session-1",'
                    '"lessonId":"22222222-2222-4222-8222-222222222222",'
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


class FailingCloseAudioSource(FakeAudioSource):
    async def close(self) -> None:
        self.closed = True
        raise RuntimeError("audio close failed")


class RecordingPublisher:
    def __init__(self) -> None:
        self.deltas: list[CaptionDelta] = []
        self.completed: list[CaptionStreamCompleted] = []

    async def publish_delta(self, event: CaptionDelta) -> None:
        self.deltas.append(event)

    async def publish_completed(self, event: CaptionStreamCompleted) -> None:
        self.completed.append(event)


class FakeSessionLease:
    def __init__(self, *, acquired: bool = True) -> None:
        self.acquired = acquired
        self.acquire_called = False
        self.released = False
        self.lost = __import__("asyncio").Event()

    async def acquire(self) -> bool:
        self.acquire_called = True
        return self.acquired

    async def wait_lost(self) -> None:
        await self.lost.wait()
        raise RuntimeError("lease lost")

    async def release(self) -> None:
        self.released = True


class FakeLifecycleReporter:
    def __init__(self) -> None:
        self.events: list[tuple[LiveAgentState, LiveAgentError | None]] = []
        self.closed = False

    async def report(
        self, state: LiveAgentState, error: LiveAgentError | None = None
    ) -> None:
        self.events.append((state, error))

    async def close(self) -> None:
        self.closed = True


class AmbiguousSuccessReporter(FakeLifecycleReporter):
    async def report(
        self, state: LiveAgentState, error: LiveAgentError | None = None
    ) -> None:
        await super().report(state, error)
        if state == "SUCCEEDED":
            raise TimeoutError("success response was lost")


def reporter_factory(reporter: FakeLifecycleReporter):
    return lambda _metadata, _job_id: reporter


class BlockingFinishEngine(StubStreamingEngine):
    def __init__(self) -> None:
        super().__init__()
        self.finish_started = asyncio.Event()
        self.allow_finish = asyncio.Event()

    async def finish(self) -> None:
        self.finish_started.set()
        await self.allow_finish.wait()
        await super().finish()


async def test_room_job_wires_metadata_audio_engine_and_caption_contract() -> None:
    context = FakeContext()
    source = FakeAudioSource()
    publisher = RecordingPublisher()
    lease = FakeSessionLease()
    reporter = FakeLifecycleReporter()

    await run_room_job(
        context,
        StubStreamingEngine("조각"),
        publisher,
        audio_source_factory=lambda _context, _identity: source,
        session_lease_factory=lambda _session_id, _owner_id: lease,
        lifecycle_reporter_factory=reporter_factory(reporter),
    )

    assert source.connected is True
    assert source.closed is True
    assert [event.delta for event in publisher.deltas] == ["조각", "조각"]
    assert [event.sequence for event in publisher.deltas] == [1, 2]
    assert publisher.completed[0].last_sequence == 2
    assert context.log_context_fields["session_id"] == "session-1"
    assert lease.released is True
    assert [state for state, _error in reporter.events] == [
        "ROOM_CONNECTED",
        "WAITING_INSTRUCTOR",
        "MIC_SUBSCRIBED",
        "STT_RUNNING",
        "STOPPING",
        "SUCCEEDED",
    ]
    assert reporter.closed is True


async def test_room_job_closes_engine_and_source_when_livekit_connect_fails() -> None:
    context = FakeContext()
    source = FailingAudioSource()
    engine = StubStreamingEngine()
    publisher = RecordingPublisher()
    lease = FakeSessionLease()
    reporter = FakeLifecycleReporter()

    with pytest.raises(ConnectionError, match="livekit unavailable"):
        await run_room_job(
            context,
            engine,
            publisher,
            audio_source_factory=lambda _context, _identity: source,
            session_lease_factory=lambda _session_id, _owner_id: lease,
            lifecycle_reporter_factory=reporter_factory(reporter),
        )

    assert source.closed is True
    assert engine.started is False
    assert lease.released is True
    assert reporter.events[-1][0] == "FAILED"
    assert reporter.closed is True


async def test_duplicate_session_stops_before_audio_and_engine_start() -> None:
    context = FakeContext()
    source = FakeAudioSource()
    engine = StubStreamingEngine()
    lease = FakeSessionLease(acquired=False)
    reporter = FakeLifecycleReporter()

    with pytest.raises(DuplicateSessionJobError, match="session-1"):
        await run_room_job(
            context,
            engine,
            RecordingPublisher(),
            audio_source_factory=lambda _context, _identity: source,
            session_lease_factory=lambda _session_id, _owner_id: lease,
            lifecycle_reporter_factory=reporter_factory(reporter),
        )

    assert source.connected is False
    assert engine.started is False
    assert lease.released is False
    assert reporter.events[-1][0] == "FAILED"
    assert reporter.events[-1][1] is not None
    assert reporter.events[-1][1].code == "DUPLICATE_SESSION"
    assert reporter.closed is True


async def test_lease_loss_during_finish_prevents_completion() -> None:
    source = FakeAudioSource()
    engine = BlockingFinishEngine()
    publisher = RecordingPublisher()
    lease = FakeSessionLease()
    reporter = FakeLifecycleReporter()
    job = asyncio.create_task(
        run_room_job(
            FakeContext(),
            engine,
            publisher,
            audio_source_factory=lambda _context, _identity: source,
            session_lease_factory=lambda _session_id, _owner_id: lease,
            lifecycle_reporter_factory=reporter_factory(reporter),
        )
    )
    await engine.finish_started.wait()

    lease.lost.set()

    with pytest.raises(RuntimeError, match="lease lost"):
        await job
    assert publisher.completed == []
    assert source.closed is True
    assert lease.released is True
    assert reporter.events[-1][0] == "FAILED"
    assert all(state != "SUCCEEDED" for state, _error in reporter.events)


async def test_factory_failure_after_acquire_still_releases_lease() -> None:
    lease = FakeSessionLease()
    reporter = FakeLifecycleReporter()

    def fail_factory(_context: object, _identity: str) -> FakeAudioSource:
        raise RuntimeError("source factory failed")

    with pytest.raises(RuntimeError, match="source factory failed"):
        await run_room_job(
            FakeContext(),
            StubStreamingEngine(),
            RecordingPublisher(),
            audio_source_factory=fail_factory,
            session_lease_factory=lambda _session_id, _owner_id: lease,
            lifecycle_reporter_factory=reporter_factory(reporter),
        )

    assert lease.released is True
    assert reporter.closed is True


async def test_reporter_factory_failure_happens_before_lease_acquire() -> None:
    lease = FakeSessionLease()

    def fail_reporter_factory(_metadata: object, _job_id: str) -> FakeLifecycleReporter:
        raise RuntimeError("reporter factory failed")

    with pytest.raises(RuntimeError, match="reporter factory failed"):
        await run_room_job(
            FakeContext(),
            StubStreamingEngine(),
            RecordingPublisher(),
            audio_source_factory=lambda _context, _identity: FakeAudioSource(),
            session_lease_factory=lambda _session_id, _owner_id: lease,
            lifecycle_reporter_factory=fail_reporter_factory,
        )

    assert lease.acquire_called is False
    assert lease.released is False


async def test_source_close_failure_does_not_skip_lease_release() -> None:
    source = FailingCloseAudioSource()
    lease = FakeSessionLease()
    reporter = FakeLifecycleReporter()

    with pytest.raises(RuntimeError, match="audio close failed"):
        await run_room_job(
            FakeContext(),
            StubStreamingEngine(),
            RecordingPublisher(),
            audio_source_factory=lambda _context, _identity: source,
            session_lease_factory=lambda _session_id, _owner_id: lease,
            lifecycle_reporter_factory=reporter_factory(reporter),
        )

    assert lease.released is True
    assert reporter.closed is True


async def test_ambiguous_success_delivery_reports_failure_for_first_terminal_wins() -> None:
    reporter = AmbiguousSuccessReporter()

    with pytest.raises(TimeoutError, match="success response was lost"):
        await run_room_job(
            FakeContext(),
            StubStreamingEngine(),
            RecordingPublisher(),
            audio_source_factory=lambda _context, _identity: FakeAudioSource(),
            session_lease_factory=lambda _session_id, _owner_id: FakeSessionLease(),
            lifecycle_reporter_factory=reporter_factory(reporter),
        )

    terminal_states = [
        state for state, _error in reporter.events if state in {"SUCCEEDED", "FAILED"}
    ]
    assert terminal_states == ["SUCCEEDED", "FAILED"]
