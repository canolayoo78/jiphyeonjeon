from __future__ import annotations

import asyncio
from collections.abc import Callable
from collections.abc import Awaitable
from typing import Any, Protocol, TypeVar

from app.captions.pipeline import CaptionPipeline, CaptionPublisher
from app.jobs.metadata import JobMetadata
from app.jobs.lifecycle import LifecycleFailure, LifecycleReporter, classify_failure
from app.livekit.audio_source import LiveKitInstructorAudioSource
from app.stt.engine import SttStreamContext, StreamingSttEngine


class AudioSource(Protocol):
    async def connect(self) -> None: ...

    def chunks(self) -> Any: ...

    async def close(self) -> None: ...


AudioSourceFactory = Callable[[Any, str], AudioSource]


class SessionLease(Protocol):
    async def acquire(self) -> bool: ...

    async def wait_lost(self) -> None: ...

    async def release(self) -> None: ...


SessionLeaseFactory = Callable[[str, str], SessionLease]
LifecycleReporterFactory = Callable[[JobMetadata, str], LifecycleReporter]


class DuplicateSessionJobError(LifecycleFailure):
    error_code = "DUPLICATE_SESSION"
    public_message = "another realtime-agent job already owns this session"
    retryable = False


_T = TypeVar("_T")


async def run_room_job(
    context: Any,
    engine: StreamingSttEngine,
    publisher: CaptionPublisher,
    *,
    audio_source_factory: AudioSourceFactory = LiveKitInstructorAudioSource,
    session_lease_factory: SessionLeaseFactory,
    lifecycle_reporter_factory: LifecycleReporterFactory,
) -> None:
    metadata = JobMetadata.parse(context.job.metadata)
    room_name = context.job.room.name
    if room_name != context.room.name:
        raise ValueError(
            f"assigned room does not match connected room: {room_name} != {context.room.name}"
        )

    context.log_context_fields = {
        "session_id": metadata.session_id,
        "lesson_id": str(metadata.lesson_id),
        "room_name": room_name,
        "job_id": context.job.id,
        "worker_id": context.worker_id,
        "correlation_id": metadata.correlation_id,
    }
    lease = session_lease_factory(metadata.session_id, context.job.id)
    reporter: LifecycleReporter | None = None
    source: AudioSource | None = None
    pipeline: CaptionPipeline | None = None
    lease_task: asyncio.Task[None] | None = None
    lease_acquired = False
    failure: BaseException | None = None
    failure_traceback = None
    try:
        reporter = lifecycle_reporter_factory(metadata, context.job.id)
        lease_acquired = await lease.acquire()
        if not lease_acquired:
            raise DuplicateSessionJobError(
                f"active realtime-agent already owns session: {metadata.session_id}"
            )
        lease_task = asyncio.create_task(lease.wait_lost())
        source = audio_source_factory(context, metadata.instructor_identity)
        pipeline = CaptionPipeline(engine, publisher)
        await _while_lease_held(source.connect(), lease_task)
        await _while_lease_held(reporter.report("ROOM_CONNECTED"), lease_task)
        await _while_lease_held(reporter.report("WAITING_INSTRUCTOR"), lease_task)
        await _while_lease_held(
            pipeline.start(
                SttStreamContext(
                    session_id=metadata.session_id,
                    participant_identity=metadata.instructor_identity,
                )
            ),
            lease_task,
        )
        await _while_lease_held(
            _consume_audio(source, pipeline, reporter), lease_task
        )
        await _while_lease_held(reporter.report("STOPPING"), lease_task)
        await _while_lease_held(pipeline.finish(), lease_task)
        await _while_lease_held(reporter.report("SUCCEEDED"), lease_task)
    except BaseException as exc:
        failure = exc
        failure_traceback = exc.__traceback__
        if pipeline is not None:
            await asyncio.gather(pipeline.abort(), return_exceptions=True)
        if reporter is not None:
            await asyncio.gather(
                reporter.report("FAILED", classify_failure(exc)), return_exceptions=True
            )
    finally:
        if lease_task is not None and not lease_task.done():
            lease_task.cancel()
        if lease_task is not None:
            await asyncio.gather(lease_task, return_exceptions=True)
        cleanup = []
        if lease_acquired:
            cleanup.append(lease.release())
        if reporter is not None:
            cleanup.append(reporter.close())
        if source is not None:
            cleanup.append(source.close())
        cleanup_results = await asyncio.gather(*cleanup, return_exceptions=True)

    if failure is not None:
        raise failure.with_traceback(failure_traceback)
    cleanup_failures = [result for result in cleanup_results if isinstance(result, BaseException)]
    if cleanup_failures:
        raise cleanup_failures[0]


async def _while_lease_held(
    operation: Awaitable[_T], lease_task: asyncio.Task[None]
) -> _T:
    operation_task = asyncio.create_task(operation)
    done, _pending = await asyncio.wait(
        {operation_task, lease_task}, return_when=asyncio.FIRST_COMPLETED
    )
    if lease_task in done:
        if not operation_task.done():
            operation_task.cancel()
        await asyncio.gather(operation_task, return_exceptions=True)
        await lease_task
        raise AssertionError("lease loss must raise")
    result = await operation_task
    if lease_task.done():
        await lease_task
    return result


async def _consume_audio(
    source: AudioSource,
    pipeline: CaptionPipeline,
    reporter: LifecycleReporter,
) -> None:
    first_chunk = True
    async for chunk in source.chunks():
        if first_chunk:
            await reporter.report("MIC_SUBSCRIBED")
            await reporter.report("STT_RUNNING")
            first_chunk = False
        await pipeline.push_audio(chunk)
