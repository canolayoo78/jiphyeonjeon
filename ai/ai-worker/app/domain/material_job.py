from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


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
    courseId: int = Field(gt=0)
    lessonId: int = Field(gt=0)
    materialId: int = Field(gt=0)
    materialVersion: int = Field(gt=0)
    inputRef: InputRef
    correlationId: str = Field(min_length=1, max_length=128)
