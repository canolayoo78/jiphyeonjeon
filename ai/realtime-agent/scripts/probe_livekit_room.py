"""Join a LiveKit room with a participant token and print read-only room details."""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from livekit import rtc

PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from app.config import load_local_env  # noqa: E402


class TrackPublication(Protocol):
    sid: str
    name: str
    kind: object
    source: object
    muted: bool


class Participant(Protocol):
    identity: str
    track_publications: Mapping[str, TrackPublication]


class ProbeRoom(Protocol):
    name: str
    local_participant: Participant
    remote_participants: Mapping[str, Participant]

    async def connect(self, url: str, token: str, options: rtc.RoomOptions) -> None: ...

    async def disconnect(self) -> None: ...


@dataclass(frozen=True, slots=True)
class ProbeSettings:
    url: str
    token: str

    @classmethod
    def from_env(cls) -> ProbeSettings:
        load_local_env()
        settings = cls(
            url=os.getenv("LIVEKIT_URL", "").strip(),
            token=os.getenv("LIVEKIT_TOKEN", "").strip(),
        )
        missing = [
            name
            for name, value in (("LIVEKIT_URL", settings.url), ("LIVEKIT_TOKEN", settings.token))
            if not value
        ]
        if missing:
            raise RuntimeError(f"missing required probe settings: {', '.join(missing)}")
        return settings


def _enum_name(value: object) -> str:
    name = getattr(value, "name", None)
    return str(name) if name else str(value)


def format_room_snapshot(room: ProbeRoom) -> str:
    """Format only non-secret room state; credentials are intentionally excluded."""
    lines = [
        f"room: {room.name}",
        f"local identity: {room.local_participant.identity}",
        "remote participants:",
    ]
    participants = sorted(room.remote_participants.values(), key=lambda item: item.identity)
    if not participants:
        lines.append("- (none)")
        return "\n".join(lines)

    for participant in participants:
        lines.append(f"- {participant.identity}")
        publications = sorted(
            participant.track_publications.values(), key=lambda item: (item.source, item.sid)
        )
        microphones = [
            publication
            for publication in publications
            if publication.source == rtc.TrackSource.SOURCE_MICROPHONE
        ]
        if not microphones:
            lines.append("  microphone: none")
            continue
        for publication in microphones:
            lines.append(
                "  microphone: "
                f"sid={publication.sid} name={publication.name or '-'} "
                f"kind={_enum_name(publication.kind)} muted={str(publication.muted).lower()}"
            )
    return "\n".join(lines)


async def probe_room(settings: ProbeSettings, room: ProbeRoom | None = None) -> str:
    livekit_room = room or rtc.Room()
    try:
        await livekit_room.connect(
            settings.url,
            settings.token,
            rtc.RoomOptions(auto_subscribe=False),
        )
        return format_room_snapshot(livekit_room)
    finally:
        await livekit_room.disconnect()


async def _main() -> None:
    settings = ProbeSettings.from_env()
    print(await probe_room(settings))


if __name__ == "__main__":
    try:
        asyncio.run(_main())
    except Exception as error:
        raise SystemExit(f"LiveKit room probe failed: {error}") from error
