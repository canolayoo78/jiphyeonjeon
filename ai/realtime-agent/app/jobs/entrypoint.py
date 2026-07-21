from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from app.captions.pipeline import CaptionPipeline, CaptionPublisher
from app.jobs.metadata import JobMetadata
from app.livekit.audio_source import LiveKitInstructorAudioSource
from app.stt.engine import SttStreamContext, StreamingSttEngine


class AudioSource(Protocol):
    async def connect(self) -> None: ...

    def chunks(self) -> Any: ...

    async def close(self) -> None: ...


AudioSourceFactory = Callable[[Any, str], AudioSource]


async def run_room_job(
    context: Any,
    engine: StreamingSttEngine,
    publisher: CaptionPublisher,
    *,
    audio_source_factory: AudioSourceFactory = LiveKitInstructorAudioSource,
) -> None:
    metadata = JobMetadata.parse(context.job.metadata)
    room_name = context.job.room.name
    if room_name != context.room.name:
        raise ValueError(
            f"assigned room does not match connected room: {room_name} != {context.room.name}"
        )

    context.log_context_fields = {
        "session_id": metadata.session_id,
        "lesson_id": metadata.lesson_id,
        "room_name": room_name,
        "job_id": context.job.id,
        "worker_id": context.worker_id,
        "correlation_id": metadata.correlation_id,
    }
    source = audio_source_factory(context, metadata.instructor_identity)
    pipeline = CaptionPipeline(engine, publisher)
    try:
        await pipeline.start(
            SttStreamContext(
                session_id=metadata.session_id,
                participant_identity=metadata.instructor_identity,
            )
        )
        await source.connect()
        async for chunk in source.chunks():
            await pipeline.push_audio(chunk)
        await pipeline.finish()
    except BaseException:
        await pipeline.abort()
        raise
    finally:
        await source.close()
