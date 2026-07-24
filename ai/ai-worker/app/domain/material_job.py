from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TaskType(StrEnum):
    INDEX = "MATERIAL_INDEX"
    DELETE = "MATERIAL_DELETE"


class InputRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bucket: str = Field(min_length=1, max_length=255)
    objectKey: str = Field(min_length=1, max_length=1024)


class MaterialJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contractVersion: str = Field(pattern="^1$")
    jobId: str = Field(min_length=1, max_length=128)
    idempotencyKey: str = Field(min_length=1, max_length=256)
    taskType: TaskType
    tenantId: str = Field(min_length=1, max_length=128)
    courseId: UUID
    lessonId: UUID
    materialId: UUID
    materialVersion: int = Field(gt=0)
    inputRef: InputRef
    correlationId: str = Field(min_length=1, max_length=128)

    @field_validator("courseId", "lessonId", "materialId", mode="before")
    @classmethod
    def require_uuid_string(cls, value: object) -> object:
        if not isinstance(value, str) or len(value) != 36:
            raise ValueError("domain IDs must be 36-character UUID strings")
        return value
