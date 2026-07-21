from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from livekit import rtc
from livekit.agents import AutoSubscribe, JobContext

from app.livekit.subscription import TrackDescriptor, apply_selective_subscription
from app.stt.engine import AudioChunk

_CLOSED = object()


class LiveKitInstructorAudioSource:
    """Connect a named room job without auto-subscribe and expose instructor mic PCM.

    Event listeners are registered before connect. After connect, existing publications are scanned
    because ``track_published`` only covers publications that appear later.
    """

    def __init__(self, context: JobContext, instructor_identity: str) -> None:
        self._context = context
        self._room = context.room
        self._instructor_identity = instructor_identity
        self._queue: asyncio.Queue[AudioChunk | object] = asyncio.Queue(maxsize=64)
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._audio_end_ms = 0
        self._closed = False

        self._room.on("track_published", self._on_track_published)
        self._room.on("track_subscribed", self._on_track_subscribed)
        self._room.on("track_unsubscribed", self._on_track_unsubscribed)
        self._room.on("disconnected", self._on_disconnected)

    async def connect(self) -> None:
        await self._context.connect(auto_subscribe=AutoSubscribe.SUBSCRIBE_NONE)
        for participant in self._room.remote_participants.values():
            for publication in participant.track_publications.values():
                self._consider_publication(publication, participant)

    async def chunks(self) -> AsyncIterator[AudioChunk]:
        while True:
            item = await self._queue.get()
            if item is _CLOSED:
                return
            assert isinstance(item, AudioChunk)
            yield item

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()
        self._signal_closed()

    def _consider_publication(self, publication: Any, participant: Any) -> bool:
        descriptor = TrackDescriptor(
            participant_identity=participant.identity,
            kind="audio" if publication.kind == rtc.TrackKind.KIND_AUDIO else "other",
            source=(
                "microphone"
                if publication.source == rtc.TrackSource.SOURCE_MICROPHONE
                else "other"
            ),
        )
        return apply_selective_subscription(
            publication, descriptor, self._instructor_identity
        )

    def _on_track_published(self, publication: Any, participant: Any) -> None:
        self._consider_publication(publication, participant)

    def _on_track_subscribed(self, track: Any, publication: Any, participant: Any) -> None:
        if not self._is_selected_track(track, publication, participant):
            return
        track_sid = publication.sid
        if track_sid in self._tasks:
            return
        task = asyncio.create_task(self._consume_track(track, track_sid))
        self._tasks[track_sid] = task
        task.add_done_callback(lambda _task, sid=track_sid: self._tasks.pop(sid, None))

    def _on_track_unsubscribed(self, _track: Any, publication: Any, _participant: Any) -> None:
        task = self._tasks.pop(publication.sid, None)
        if task is not None:
            task.cancel()

    def _on_disconnected(self, *_args: Any) -> None:
        self._signal_closed()

    def _is_selected_track(self, track: Any, publication: Any, participant: Any) -> bool:
        return (
            participant.identity == self._instructor_identity
            and track.kind == rtc.TrackKind.KIND_AUDIO
            and publication.source == rtc.TrackSource.SOURCE_MICROPHONE
        )

    async def _consume_track(self, track: Any, track_sid: str) -> None:
        stream = rtc.AudioStream(track, sample_rate=48_000, num_channels=1)
        try:
            async for event in stream:
                frame = event.frame
                duration_ms = round(frame.samples_per_channel * 1000 / frame.sample_rate)
                self._audio_end_ms += duration_ms
                chunk = AudioChunk(
                    pcm=bytes(frame.data),
                    sample_rate=frame.sample_rate,
                    num_channels=frame.num_channels,
                    audio_end_ms=self._audio_end_ms,
                )
                await self._queue.put(chunk)
        except asyncio.CancelledError:
            raise
        finally:
            await stream.aclose()
            self._tasks.pop(track_sid, None)

    def _signal_closed(self) -> None:
        if self._queue.full():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            self._queue.put_nowait(_CLOSED)
        except asyncio.QueueFull:
            pass
