from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class TrackDescriptor:
    participant_identity: str
    kind: str
    source: str


class RemoteTrackPublication(Protocol):
    def set_subscribed(self, subscribed: bool) -> None: ...


def is_instructor_microphone(track: TrackDescriptor, instructor_identity: str) -> bool:
    return (
        track.participant_identity == instructor_identity
        and track.kind == "audio"
        and track.source == "microphone"
    )


def apply_selective_subscription(
    publication: RemoteTrackPublication,
    track: TrackDescriptor,
    instructor_identity: str,
) -> bool:
    wanted = is_instructor_microphone(track, instructor_identity)
    if wanted:
        publication.set_subscribed(True)
    return wanted
