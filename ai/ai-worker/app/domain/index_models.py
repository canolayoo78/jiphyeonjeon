from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ChunkRecord:
    chunk_index: int
    page: int
    text: str
    content_hash: str
    embedding: Sequence[float]


@dataclass(frozen=True, slots=True)
class StagedMaterial:
    job_id: str
    idempotency_key: str
    tenant_id: str
    course_id: UUID
    lesson_id: UUID
    material_id: UUID
    material_version: int
    source_bucket: str
    source_object_key: str
    correlation_id: str
    chunk_strategy: str
    model_name: str
    model_revision: str
