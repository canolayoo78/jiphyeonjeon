from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Protocol
from uuid import uuid4

from app.captions.models import CaptionDelta, CaptionStreamCompleted
from app.stt.engine import (
    AudioChunk,
    EngineCompleted,
    EngineWarning,
    SttStreamContext,
    StreamingSttEngine,
    TextDelta,
)


class CaptionPublisher(Protocol):
    async def publish_delta(self, event: CaptionDelta) -> None: ...

    async def publish_completed(self, event: CaptionStreamCompleted) -> None: ...


class CaptionPipeline:
    """Own one participant's engine session and normalize it to the shared caption contract."""

    def __init__(
        self,
        engine: StreamingSttEngine,
        publisher: CaptionPublisher,
        *,
        event_id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._engine = engine
        self._publisher = publisher
        self._event_id = event_id_factory or (lambda: str(uuid4()))
        self._context: SttStreamContext | None = None
        self._consumer_task: asyncio.Task[None] | None = None
        self._sequence = 0
        self._last_audio_end_ms = 0
        self._last_emitted_audio_end_ms = 0
        self._completed = asyncio.Event()
        self._failure: BaseException | None = None
        self._closed = False
        self._stt_session_id: str | None = None

    async def start(self, context: SttStreamContext) -> None:
        if self._context is not None:
            raise RuntimeError("caption pipeline already started")
        self._context = context
        started = await self._engine.start_stream(context)
        self._stt_session_id = started.stt_session_id
        self._consumer_task = asyncio.create_task(self._consume_events())

    async def push_audio(self, chunk: AudioChunk) -> None:
        if self._context is None:
            raise RuntimeError("caption pipeline is not started")
        self._raise_failure()
        self._last_audio_end_ms = max(self._last_audio_end_ms, chunk.audio_end_ms)
        await self._engine.push_audio(chunk)
        self._raise_failure()

    async def finish(self, reason: str = "SESSION_ENDED") -> CaptionStreamCompleted:
        if self._context is None or self._consumer_task is None:
            raise RuntimeError("caption pipeline is not started")
        try:
            await self._engine.finish()
            await self._completed.wait()
            await self._consumer_task
            if self._failure is not None:
                raise self._failure
            completed = CaptionStreamCompleted(
                event_id=self._event_id(),
                session_id=self._context.session_id,
                last_sequence=self._sequence,
                audio_end_ms=self._last_audio_end_ms,
                reason=reason,
            )
            await self._publisher.publish_completed(completed)
            return completed
        except BaseException:
            await self._cancel_consumer()
            raise
        finally:
            await self._engine.close()
            self._closed = True

    async def abort(self) -> None:
        if self._closed:
            return
        await self._cancel_consumer()
        await self._engine.close()
        self._closed = True

    async def _cancel_consumer(self) -> None:
        if self._consumer_task is not None and not self._consumer_task.done():
            self._consumer_task.cancel()
            await asyncio.gather(self._consumer_task, return_exceptions=True)

    async def _consume_events(self) -> None:
        assert self._context is not None
        try:
            async for event in self._engine.events():
                if isinstance(event, TextDelta):
                    if not event.text:
                        continue
                    event_audio_end_ms = max(
                        event.audio_end_ms, self._last_emitted_audio_end_ms, 0
                    )
                    self._last_emitted_audio_end_ms = event_audio_end_ms
                    self._sequence += 1
                    await self._publisher.publish_delta(
                        CaptionDelta(
                            event_id=self._event_id(),
                            session_id=self._context.session_id,
                            stt_session_id=self._stt_session_id or self._context.session_id,
                            sequence=self._sequence,
                            audio_end_ms=event_audio_end_ms,
                            delta=event.text,
                        )
                    )
                elif isinstance(event, EngineWarning):
                    continue
                elif isinstance(event, EngineCompleted):
                    self._last_audio_end_ms = max(self._last_audio_end_ms, event.audio_end_ms)
                    break
        except BaseException as exc:
            self._failure = exc
        finally:
            self._completed.set()

    def _raise_failure(self) -> None:
        if self._failure is not None:
            raise self._failure
