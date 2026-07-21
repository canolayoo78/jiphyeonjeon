import pytest

from app.adapters.redis_session_lease import SessionLeaseLostError
from app.jobs.lifecycle import classify_failure
from app.livekit.audio_source import AudioSourceError


@pytest.mark.parametrize(
    ("failure", "code", "retryable"),
    [
        (AudioSourceError("audio"), "AUDIO_SOURCE_FAILED", True),
        (SessionLeaseLostError("lease"), "SESSION_LEASE_LOST", True),
    ],
)
def test_classifies_public_lifecycle_failures(
    failure: BaseException, code: str, retryable: bool
) -> None:
    classified = classify_failure(failure)

    assert classified.code == code
    assert classified.retryable is retryable
