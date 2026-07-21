from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from uuid import uuid4

from app.stt.engine import (
    AudioChunk,
    EngineCapabilities,
    EngineCompleted,
    EngineEvent,
    EngineWarning,
    SttStreamContext,
    SttStreamStarted,
    TextDelta,
)
from app.audio.segmentation import SpeechSegment, VadSegmenter

_STOP = object()
_FAILED = object()


class SegmentedStreamingEngine(ABC):
    """Shared bounded, serial segment lifecycle for non-overlapping provider sessions."""

    def __init__(self, provider: str, *, segment_queue_size: int = 8) -> None:
        self._provider = provider
        self._segmenter = VadSegmenter()
        self._segments: asyncio.Queue[SpeechSegment | object] = asyncio.Queue(segment_queue_size)
        self._events: asyncio.Queue[EngineEvent | tuple[object, BaseException]] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None
        self._started = False
        self._last_audio_end_ms = 0

    @property
    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(sample_rate=16_000, provider_endpointing=False)

    async def start_stream(self, context: SttStreamContext) -> SttStreamStarted:
        if self._started:
            raise RuntimeError("STT stream already started")
        self._started = True
        self._worker = asyncio.create_task(self._run_segments(context))
        return SttStreamStarted(f"{self._provider}:{uuid4()}")

    async def push_audio(self, chunk: AudioChunk) -> None:
        if not self._started:
            raise RuntimeError("STT stream is not started")
        self._raise_worker_failure()
        self._last_audio_end_ms = max(self._last_audio_end_ms, chunk.audio_end_ms)
        for segment in self._segmenter.push(chunk):
            await self._segments.put(segment)

    async def events(self) -> AsyncIterator[EngineEvent]:
        while True:
            event = await self._events.get()
            if isinstance(event, tuple) and event[0] is _FAILED:
                raise event[1]
            yield event
            if isinstance(event, EngineCompleted):
                return

    async def finish(self) -> None:
        self._raise_worker_failure()
        for segment in self._segmenter.finish():
            await self._segments.put(segment)
        await self._segments.put(_STOP)

    async def close(self) -> None:
        if self._worker is not None and not self._worker.done():
            self._worker.cancel()
            await asyncio.gather(self._worker, return_exceptions=True)
        await self._close_provider()
        self._started = False

    async def _run_segments(self, context: SttStreamContext) -> None:
        try:
            while (item := await self._segments.get()) is not _STOP:
                assert isinstance(item, SpeechSegment)
                async for text in self._transcribe(item, context):
                    if text:
                        await self._events.put(TextDelta(text, item.end_ms))
            await self._events.put(EngineCompleted(self._last_audio_end_ms))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await self._events.put(EngineWarning("PROVIDER_ERROR", str(exc)))
            await self._events.put((_FAILED, exc))
            raise

    def _raise_worker_failure(self) -> None:
        if self._worker is None or not self._worker.done() or self._worker.cancelled():
            return
        failure = self._worker.exception()
        if failure is not None:
            raise failure

    @abstractmethod
    def _transcribe(
        self, segment: SpeechSegment, context: SttStreamContext
    ) -> AsyncIterator[str]: ...

    async def _close_provider(self) -> None:
        pass
