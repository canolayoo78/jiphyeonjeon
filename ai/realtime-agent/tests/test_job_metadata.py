from uuid import UUID

import pytest

from app.jobs.metadata import InvalidJobMetadataError, JobMetadata


LESSON_ID = "22222222-2222-4222-8222-222222222222"


def test_parses_dispatch_metadata_contract() -> None:
    metadata = JobMetadata.parse(
        f'{{"contractVersion":"1","sessionId":"session-1","lessonId":"{LESSON_ID}",'
        '"instructorIdentity":"instructor:user-42","correlationId":"trace-1"}'
    )

    assert metadata.session_id == "session-1"
    assert metadata.lesson_id == UUID(LESSON_ID)
    assert metadata.instructor_identity == "instructor:user-42"


@pytest.mark.parametrize(
    "raw",
    [
        "not-json",
        "[]",
        f'{{"contractVersion":"2","sessionId":"s","lessonId":"{LESSON_ID}",'
        '"instructorIdentity":"i","correlationId":"c"}',
        '{"contractVersion":"1","sessionId":"s","lessonId":20,'
        '"instructorIdentity":"i","correlationId":"c"}',
        '{"contractVersion":"1","sessionId":"s","lessonId":true,'
        '"instructorIdentity":"i","correlationId":"c"}',
        '{"contractVersion":"1","sessionId":"s","lessonId":"not-a-uuid",'
        '"instructorIdentity":"i","correlationId":"c"}',
        f'{{"contractVersion":"1","sessionId":123,"lessonId":"{LESSON_ID}",'
        '"instructorIdentity":"i","correlationId":"c"}',
        f'{{"contractVersion":"1","sessionId":"../unsafe","lessonId":"{LESSON_ID}",'
        '"instructorIdentity":"i","correlationId":"c"}',
        f'{{"contractVersion":"1","sessionId":" session-1 ","lessonId":"{LESSON_ID}",'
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
        + f'","lessonId":"{LESSON_ID}","instructorIdentity":"i","correlationId":"c"}}'
    )

    assert metadata.session_id == accepted

    rejected = "s" * 129
    with pytest.raises(InvalidJobMetadataError, match="sessionId"):
        JobMetadata.parse(
            '{"contractVersion":"1","sessionId":"'
            + rejected
            + f'","lessonId":"{LESSON_ID}","instructorIdentity":"i","correlationId":"c"}}'
        )
