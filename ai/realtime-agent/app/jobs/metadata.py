import json
import re
from dataclasses import dataclass
from uuid import UUID


class InvalidJobMetadataError(ValueError):
    pass


_SESSION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


@dataclass(frozen=True, slots=True)
class JobMetadata:
    contract_version: str
    session_id: str
    lesson_id: UUID
    instructor_identity: str
    correlation_id: str

    @classmethod
    def parse(cls, raw: str) -> "JobMetadata":
        try:
            value = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise InvalidJobMetadataError("job metadata must be valid JSON") from exc
        if not isinstance(value, dict):
            raise InvalidJobMetadataError("job metadata must be a JSON object")

        required = (
            "contractVersion",
            "sessionId",
            "lessonId",
            "instructorIdentity",
            "correlationId",
        )
        missing = [name for name in required if value.get(name) in (None, "")]
        if missing:
            raise InvalidJobMetadataError(f"missing metadata fields: {', '.join(missing)}")
        if value["contractVersion"] != "1":
            raise InvalidJobMetadataError(
                f"unsupported contractVersion: {value['contractVersion']}"
            )
        raw_lesson_id = value["lessonId"]
        if not isinstance(raw_lesson_id, str) or len(raw_lesson_id) != 36:
            raise InvalidJobMetadataError("lessonId must be a UUID string")
        try:
            lesson_id = UUID(raw_lesson_id)
        except ValueError as exc:
            raise InvalidJobMetadataError("lessonId must be a UUID string") from exc
        if not isinstance(value["sessionId"], str) or not _SESSION_ID.fullmatch(
            value["sessionId"]
        ):
            raise InvalidJobMetadataError(
                "sessionId must be a 1-128 character safe identifier"
            )

        return cls(
            contract_version=value["contractVersion"],
            session_id=value["sessionId"],
            lesson_id=lesson_id,
            instructor_identity=str(value["instructorIdentity"]),
            correlation_id=str(value["correlationId"]),
        )
