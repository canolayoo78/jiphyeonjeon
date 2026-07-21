import pytest

from app.jobs.metadata import InvalidJobMetadataError, JobMetadata


def test_parses_dispatch_metadata_contract() -> None:
    metadata = JobMetadata.parse(
        '{"contractVersion":"1","sessionId":"session-1","lessonId":20,'
        '"instructorIdentity":"instructor:user-42","correlationId":"trace-1"}'
    )

    assert metadata.session_id == "session-1"
    assert metadata.lesson_id == 20
    assert metadata.instructor_identity == "instructor:user-42"


@pytest.mark.parametrize(
    "raw",
    [
        "not-json",
        "[]",
        '{"contractVersion":"2","sessionId":"s","lessonId":1,'
        '"instructorIdentity":"i","correlationId":"c"}',
        '{"contractVersion":"1","sessionId":"s","lessonId":true,'
        '"instructorIdentity":"i","correlationId":"c"}',
        '{"contractVersion":"1","sessionId":123,"lessonId":1,'
        '"instructorIdentity":"i","correlationId":"c"}',
        '{"contractVersion":"1","sessionId":"../unsafe","lessonId":1,'
        '"instructorIdentity":"i","correlationId":"c"}',
        '{"contractVersion":"1","sessionId":" session-1 ","lessonId":1,'
        '"instructorIdentity":"i","correlationId":"c"}',
    ],
)
def test_rejects_invalid_dispatch_metadata(raw: str) -> None:
    with pytest.raises(InvalidJobMetadataError):
        JobMetadata.parse(raw)


def test_session_id_length_boundary() -> None:
    accepted = "s" * 128
    metadata = JobMetadata.parse(
        '{"contractVersion":"1","sessionId":"'
        + accepted
        + '","lessonId":1,"instructorIdentity":"i","correlationId":"c"}'
    )

    assert metadata.session_id == accepted

    rejected = "s" * 129
    with pytest.raises(InvalidJobMetadataError, match="sessionId"):
        JobMetadata.parse(
            '{"contractVersion":"1","sessionId":"'
            + rejected
            + '","lessonId":1,"instructorIdentity":"i","correlationId":"c"}'
        )
