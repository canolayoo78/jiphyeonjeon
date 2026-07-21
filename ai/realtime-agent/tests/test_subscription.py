import pytest

from app.livekit.subscription import (
    TrackDescriptor,
    apply_selective_subscription,
    is_instructor_microphone,
)


class FakePublication:
    def __init__(self) -> None:
        self.subscribed = False

    def set_subscribed(self, subscribed: bool) -> None:
        self.subscribed = subscribed


@pytest.mark.parametrize(
    ("identity", "kind", "source", "expected"),
    [
        ("instructor:1", "audio", "microphone", True),
        ("student:1", "audio", "microphone", False),
        ("instructor:1", "audio", "screen_share_audio", False),
        ("instructor:1", "video", "camera", False),
    ],
)
def test_only_instructor_microphone_is_selected(
    identity: str, kind: str, source: str, expected: bool
) -> None:
    track = TrackDescriptor(identity, kind, source)
    assert is_instructor_microphone(track, "instructor:1") is expected


def test_unwanted_publication_is_never_subscribed() -> None:
    publication = FakePublication()
    track = TrackDescriptor("student:1", "audio", "microphone")

    assert apply_selective_subscription(publication, track, "instructor:1") is False
    assert publication.subscribed is False
