from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

import pytest
from livekit import rtc
from livekit.agents import AutoSubscribe

from app.livekit.audio_source import AudioSourceError, LiveKitInstructorAudioSource


class FakeRoom:
    def __init__(self) -> None:
        self.handlers: dict[str, object] = {}
        self.remote_participants: dict[str, FakeParticipant] = {}

    def on(self, event: str, callback: object) -> None:
        self.handlers[event] = callback

    def off(self, event: str, callback: object) -> None:
        if self.handlers.get(event) == callback:
            self.handlers.pop(event)


class FakeContext:
    def __init__(self, room: FakeRoom) -> None:
        self.room = room
        self.auto_subscribe: AutoSubscribe | None = None

    async def connect(self, *, auto_subscribe: AutoSubscribe) -> None:
        self.auto_subscribe = auto_subscribe


class FakePublication:
    def __init__(self, kind: object, source: object, sid: str = "track-1") -> None:
        self.kind = kind
        self.source = source
        self.sid = sid
        self.subscribed = False

    def set_subscribed(self, subscribed: bool) -> None:
        self.subscribed = subscribed


@dataclass
class FakeParticipant:
    identity: str
    track_publications: dict[str, FakePublication] = field(default_factory=dict)


async def test_connect_disables_auto_subscribe_and_scans_existing_tracks() -> None:
    room = FakeRoom()
    instructor_mic = FakePublication(
        rtc.TrackKind.KIND_AUDIO, rtc.TrackSource.SOURCE_MICROPHONE
    )
    student_mic = FakePublication(
        rtc.TrackKind.KIND_AUDIO, rtc.TrackSource.SOURCE_MICROPHONE, "track-2"
    )
    room.remote_participants = {
        "instructor:1": FakeParticipant("instructor:1", {"track-1": instructor_mic}),
        "student:1": FakeParticipant("student:1", {"track-2": student_mic}),
    }
    context = FakeContext(room)
    source = LiveKitInstructorAudioSource(context, "instructor:1")  # type: ignore[arg-type]

    await source.connect()

    assert context.auto_subscribe is AutoSubscribe.SUBSCRIBE_NONE
    assert instructor_mic.subscribed is True
    assert student_mic.subscribed is False
    await source.close()


def test_new_publication_uses_the_same_selection_policy() -> None:
    room = FakeRoom()
    LiveKitInstructorAudioSource(FakeContext(room), "instructor:1")  # type: ignore[arg-type]
    callback = room.handlers["track_published"]
    screen_audio = FakePublication(
        rtc.TrackKind.KIND_AUDIO, rtc.TrackSource.SOURCE_SCREENSHARE_AUDIO
    )
    microphone = FakePublication(
        rtc.TrackKind.KIND_AUDIO, rtc.TrackSource.SOURCE_MICROPHONE, "track-2"
    )
    participant = FakeParticipant("instructor:1")

    callback(screen_audio, participant)  # type: ignore[operator]
    callback(microphone, participant)  # type: ignore[operator]

    assert screen_audio.subscribed is False
    assert microphone.subscribed is True


async def test_audio_stream_failure_reaches_chunk_consumer(monkeypatch: pytest.MonkeyPatch) -> None:
    room = FakeRoom()
    source = LiveKitInstructorAudioSource(FakeContext(room), "instructor:1")  # type: ignore[arg-type]
    publication = FakePublication(
        rtc.TrackKind.KIND_AUDIO, rtc.TrackSource.SOURCE_MICROPHONE
    )
    participant = FakeParticipant("instructor:1")
    stream_closed = asyncio.Event()

    class FailingAudioStream:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def __aiter__(self) -> FailingAudioStream:
            return self

        async def __anext__(self) -> object:
            raise RuntimeError("audio read failed")

        async def aclose(self) -> None:
            stream_closed.set()

    monkeypatch.setattr(rtc, "AudioStream", FailingAudioStream)
    subscribed = room.handlers["track_subscribed"]
    subscribed(  # type: ignore[operator]
        type("FakeTrack", (), {"kind": rtc.TrackKind.KIND_AUDIO})(),
        publication,
        participant,
    )

    with pytest.raises(AudioSourceError, match="track_sid=track-1") as exc_info:
        await anext(source.chunks())

    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert stream_closed.is_set()
    await source.close()


async def test_closed_source_ignores_late_track_subscription() -> None:
    room = FakeRoom()
    source = LiveKitInstructorAudioSource(FakeContext(room), "instructor:1")  # type: ignore[arg-type]
    subscribed = room.handlers["track_subscribed"]
    await source.close()

    subscribed(  # type: ignore[operator]
        type("FakeTrack", (), {"kind": rtc.TrackKind.KIND_AUDIO})(),
        FakePublication(rtc.TrackKind.KIND_AUDIO, rtc.TrackSource.SOURCE_MICROPHONE),
        FakeParticipant("instructor:1"),
    )

    assert source._tasks == {}
    assert room.handlers == {}


async def test_disconnect_is_reported_as_failure_and_blocks_new_tracks() -> None:
    room = FakeRoom()
    source = LiveKitInstructorAudioSource(FakeContext(room), "instructor:1")  # type: ignore[arg-type]
    disconnected = room.handlers["disconnected"]
    subscribed = room.handlers["track_subscribed"]

    disconnected()  # type: ignore[operator]
    subscribed(  # type: ignore[operator]
        type("FakeTrack", (), {"kind": rtc.TrackKind.KIND_AUDIO})(),
        FakePublication(rtc.TrackKind.KIND_AUDIO, rtc.TrackSource.SOURCE_MICROPHONE),
        FakeParticipant("instructor:1"),
    )

    with pytest.raises(AudioSourceError, match="track_sid=room") as exc_info:
        await anext(source.chunks())

    assert isinstance(exc_info.value.__cause__, ConnectionError)
    assert source._tasks == {}
    await source.close()
    assert room.handlers == {}


async def test_resubscribe_with_same_sid_keeps_new_consumer_tracked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room = FakeRoom()
    source = LiveKitInstructorAudioSource(FakeContext(room), "instructor:1")  # type: ignore[arg-type]
    publication = FakePublication(
        rtc.TrackKind.KIND_AUDIO, rtc.TrackSource.SOURCE_MICROPHONE
    )
    participant = FakeParticipant("instructor:1")

    class BlockingAudioStream:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            self._wait_forever = asyncio.Event()

        def __aiter__(self) -> BlockingAudioStream:
            return self

        async def __anext__(self) -> object:
            await self._wait_forever.wait()
            raise StopAsyncIteration

        async def aclose(self) -> None:
            pass

    monkeypatch.setattr(rtc, "AudioStream", BlockingAudioStream)
    track = type("FakeTrack", (), {"kind": rtc.TrackKind.KIND_AUDIO})()
    subscribed = room.handlers["track_subscribed"]
    unsubscribed = room.handlers["track_unsubscribed"]

    subscribed(track, publication, participant)  # type: ignore[operator]
    await asyncio.sleep(0)
    old_task = source._tasks[publication.sid]
    unsubscribed(track, publication, participant)  # type: ignore[operator]
    subscribed(track, publication, participant)  # type: ignore[operator]
    new_task = source._tasks[publication.sid]
    await asyncio.sleep(0)

    assert old_task is not new_task
    assert source._tasks[publication.sid] is new_task
    await source.close()
    assert new_task.done()
