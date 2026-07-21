from dataclasses import dataclass, field

import pytest
from livekit import rtc

from scripts.probe_livekit_room import ProbeSettings, format_room_snapshot, probe_room


@dataclass
class FakePublication:
    sid: str
    name: str
    kind: object
    source: object
    muted: bool = False


@dataclass
class FakeParticipant:
    identity: str
    track_publications: dict[str, FakePublication] = field(default_factory=dict)


class FakeRoom:
    name = "existing-room"
    local_participant = FakeParticipant("probe-viewer")
    remote_participants = {
        "teacher": FakeParticipant(
            "teacher",
            {
                "mic": FakePublication(
                    sid="TR_mic",
                    name="teacher-microphone",
                    kind=rtc.TrackKind.KIND_AUDIO,
                    source=rtc.TrackSource.SOURCE_MICROPHONE,
                )
            },
        ),
        "viewer": FakeParticipant("viewer"),
    }

    def __init__(self, *, connect_error: Exception | None = None) -> None:
        self.connect_error = connect_error
        self.connect_args = None
        self.disconnected = False

    async def connect(self, url, token, options) -> None:
        self.connect_args = (url, token, options)
        if self.connect_error:
            raise self.connect_error

    async def disconnect(self) -> None:
        self.disconnected = True


def test_snapshot_includes_room_identity_and_microphone_without_credentials() -> None:
    output = format_room_snapshot(FakeRoom())

    assert "room: existing-room" in output
    assert "local identity: probe-viewer" in output
    assert "- teacher" in output
    assert "sid=TR_mic" in output
    assert "microphone: none" in output
    assert "secret-token" not in output


async def test_probe_connects_without_subscription_and_disconnects() -> None:
    room = FakeRoom()

    output = await probe_room(
        ProbeSettings(url="wss://livekit.example", token="secret-token"), room
    )

    assert "existing-room" in output
    assert room.connect_args[0:2] == ("wss://livekit.example", "secret-token")
    assert room.connect_args[2].auto_subscribe is False
    assert room.disconnected is True


async def test_probe_fails_fast_and_cleans_up_when_connect_fails() -> None:
    room = FakeRoom(connect_error=OSError("connection refused"))

    with pytest.raises(OSError, match="connection refused"):
        await probe_room(ProbeSettings(url="wss://livekit.example", token="secret-token"), room)

    assert room.disconnected is True


def test_settings_reports_missing_names_without_secret_values(monkeypatch) -> None:
    monkeypatch.setattr("scripts.probe_livekit_room.load_local_env", lambda: None)
    monkeypatch.delenv("LIVEKIT_URL", raising=False)
    monkeypatch.delenv("LIVEKIT_TOKEN", raising=False)

    with pytest.raises(RuntimeError) as exc_info:
        ProbeSettings.from_env()

    assert str(exc_info.value) == "missing required probe settings: LIVEKIT_URL, LIVEKIT_TOKEN"
