import json
from dataclasses import dataclass


class InvalidJobMetadataError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class JobMetadata:
    contract_version: str
    session_id: str
    lesson_id: int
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
        if not isinstance(value["lessonId"], int) or isinstance(value["lessonId"], bool):
            raise InvalidJobMetadataError("lessonId must be an integer")

        return cls(
            contract_version=value["contractVersion"],
            session_id=str(value["sessionId"]),
            lesson_id=value["lessonId"],
            instructor_identity=str(value["instructorIdentity"]),
            correlation_id=str(value["correlationId"]),
        )
