from __future__ import annotations

from dataclasses import dataclass, field

from livekit import rtc
from livekit.agents import AutoSubscribe

from app.livekit.audio_source import LiveKitInstructorAudioSource


class FakeRoom:
    def __init__(self) -> None:
        self.handlers: dict[str, object] = {}
        self.remote_participants: dict[str, FakeParticipant] = {}

    def on(self, event: str, callback: object) -> None:
        self.handlers[event] = callback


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
