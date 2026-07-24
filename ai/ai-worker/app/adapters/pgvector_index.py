from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.domain import ChunkRecord, StagedMaterial, StaleMaterialVersionError


class PgvectorIndexRepository:
    """Persist a complete inactive version, then switch the active pointer separately."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def stage(self, material: StagedMaterial, chunks: Sequence[ChunkRecord]) -> int:
        if not chunks:
            raise ValueError("at least one chunk is required")
        if any(len(chunk.embedding) != 1024 for chunk in chunks):
            raise ValueError("BGE-M3 embeddings must contain exactly 1024 values")

        async with self._engine.begin() as connection:
            await connection.execute(text("SET LOCAL ROLE ai_app"))
            await _lock_material(connection, material.tenant_id, material.material_id)
            delete_version = await connection.scalar(
                text(
                    """
                    SELECT max(material_version)
                    FROM ai.job_run
                    WHERE tenant_id = :tenant_id AND material_id = :material_id
                      AND task_type = 'MATERIAL_DELETE' AND status = 'SUCCEEDED'
                    """
                ),
                asdict(material),
            )
            if delete_version is not None and delete_version >= material.material_version:
                raise StaleMaterialVersionError(
                    "index operation is not newer than the completed delete version"
                )
            job_run_id = await connection.scalar(
                text(
                    """
                    INSERT INTO ai.job_run (
                      job_id, idempotency_key, task_type, tenant_id, course_id, lesson_id,
                      material_id, material_version, status, correlation_id
                    ) VALUES (
                      :job_id, :idempotency_key, 'MATERIAL_INDEX', :tenant_id, :course_id,
                      :lesson_id, :material_id, :material_version, 'RUNNING', :correlation_id
                    )
                    ON CONFLICT DO NOTHING
                    RETURNING id
                    """
                ),
                asdict(material),
            )
            if job_run_id is None:
                existing = (
                    await connection.execute(
                        text(
                            """
                            SELECT
                              jr.id, jr.tenant_id, jr.course_id, jr.lesson_id, jr.material_id,
                              jr.material_version, jr.correlation_id, mv.id AS version_id,
                              mv.source_bucket, mv.source_object_key, mv.chunk_strategy,
                              ce.model_name, ce.model_revision
                            FROM ai.job_run jr
                            JOIN ai.material_version mv ON mv.job_run_id = jr.id
                            JOIN ai.document_chunk dc ON dc.material_version_id = mv.id
                            JOIN ai.chunk_embedding ce ON ce.chunk_id = dc.id
                            WHERE jr.job_id = :job_id AND jr.idempotency_key = :idempotency_key
                            LIMIT 1
                            """
                        ),
                        asdict(material),
                    )
                ).mappings().one_or_none()
                expected_operation = (
                    material.tenant_id,
                    material.course_id,
                    material.lesson_id,
                    material.material_id,
                    material.material_version,
                    material.correlation_id,
                    material.source_bucket,
                    material.source_object_key,
                    material.chunk_strategy,
                    material.model_name,
                    material.model_revision,
                )
                stored_operation = None if existing is None else (
                    existing["tenant_id"],
                    existing["course_id"],
                    existing["lesson_id"],
                    existing["material_id"],
                    existing["material_version"],
                    existing["correlation_id"],
                    existing["source_bucket"],
                    existing["source_object_key"],
                    existing["chunk_strategy"],
                    existing["model_name"],
                    existing["model_revision"],
                )
                if stored_operation != expected_operation:
                    raise ValueError("job identity was reused with a different material operation")
                return int(existing["version_id"])

            model_run_id = await connection.scalar(
                text(
                    """
                    INSERT INTO ai.model_run (
                      task_type, provider, model_name, model_revision, dimensions, status,
                      correlation_id, ended_at
                    ) VALUES ('EMBED', 'local', :model_name, :model_revision, 1024, 'SUCCEEDED',
                              :correlation_id, now())
                    RETURNING id
                    """
                ),
                asdict(material),
            )
            version_id = await connection.scalar(
                text(
                    """
                    INSERT INTO ai.material_version (
                      tenant_id, course_id, lesson_id, material_id, material_version, state,
                      source_bucket, source_object_key, chunk_strategy, job_run_id
                    ) VALUES (
                      :tenant_id, :course_id, :lesson_id, :material_id, :material_version,
                      'BUILDING', :source_bucket, :source_object_key, :chunk_strategy, :job_run_id
                    )
                    RETURNING id
                    """
                ),
                {**asdict(material), "job_run_id": job_run_id},
            )
            for chunk in chunks:
                normalized_embedding = _normalize_vector(chunk.embedding)
                chunk_id = await connection.scalar(
                    text(
                        """
                        INSERT INTO ai.document_chunk (
                          material_version_id, chunk_index, page, text, content_hash
                        ) VALUES (:version_id, :chunk_index, :page, :text, :content_hash)
                        RETURNING id
                        """
                    ),
                    {**asdict(chunk), "version_id": version_id},
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO ai.chunk_embedding (
                          chunk_id, model_run_id, model_name, model_revision, embedding
                        ) VALUES (
                          :chunk_id, :model_run_id, :model_name, :model_revision,
                          CAST(:embedding AS vector)
                        )
                        """
                    ),
                    {
                        "chunk_id": chunk_id,
                        "model_run_id": model_run_id,
                        "model_name": material.model_name,
                        "model_revision": material.model_revision,
                        "embedding": _vector_literal(normalized_embedding),
                    },
                )
            return int(version_id)

    async def activate(self, version_id: int) -> None:
        async with self._engine.begin() as connection:
            await connection.execute(text("SET LOCAL ROLE ai_app"))
            target = (
                await connection.execute(
                    text(
                        """
                        SELECT tenant_id, material_id
                        FROM ai.material_version
                        WHERE id = :version_id
                        """
                    ),
                    {"version_id": version_id},
                )
            ).mappings().one()
            await _lock_material(connection, target["tenant_id"], target["material_id"])
            target = (
                await connection.execute(
                    text(
                        """
                        SELECT tenant_id, material_id, material_version, state
                        FROM ai.material_version
                        WHERE id = :version_id
                        FOR UPDATE
                        """
                    ),
                    {"version_id": version_id},
                )
            ).mappings().one()
            if target["state"] == "ACTIVE":
                return
            if target["state"] != "BUILDING":
                raise ValueError("only a BUILDING material version can be activated")
            active_version = await connection.scalar(
                text(
                    """
                    SELECT material_version
                    FROM ai.material_version
                    WHERE tenant_id = :tenant_id AND material_id = :material_id AND state = 'ACTIVE'
                    FOR UPDATE
                    """
                ),
                target,
            )
            target_version = target["material_version"]
            if active_version is not None and active_version >= target_version:
                raise ValueError("a newer or equal material version is already active")
            await connection.execute(
                text(
                    """
                    UPDATE ai.material_version
                    SET state = 'RETIRED', retired_at = now()
                    WHERE tenant_id = :tenant_id AND material_id = :material_id AND state = 'ACTIVE'
                    """
                ),
                target,
            )
            await connection.execute(
                text(
                    """
                    UPDATE ai.material_version
                    SET state = 'ACTIVE', activated_at = now()
                    WHERE id = :version_id
                    """
                ),
                {"version_id": version_id},
            )
            await connection.execute(
                text(
                    """
                    UPDATE ai.job_run
                    SET status = 'SUCCEEDED', ended_at = now(), updated_at = now()
                    WHERE id = (
                      SELECT job_run_id FROM ai.material_version WHERE id = :version_id
                    )
                    """
                ),
                {"version_id": version_id},
            )

    async def delete_job(self, material: StagedMaterial) -> int:
        """Delete a material index while recording an idempotent DELETE job."""
        values = asdict(material)
        async with self._engine.begin() as connection:
            await connection.execute(text("SET LOCAL ROLE ai_app"))
            await _lock_material(connection, material.tenant_id, material.material_id)
            job_run_id = await connection.scalar(
                text(
                    """
                    INSERT INTO ai.job_run (
                      job_id, idempotency_key, task_type, tenant_id, course_id, lesson_id,
                      material_id, material_version, status, correlation_id
                    ) VALUES (
                      :job_id, :idempotency_key, 'MATERIAL_DELETE', :tenant_id, :course_id,
                      :lesson_id, :material_id, :material_version, 'RUNNING', :correlation_id
                    )
                    ON CONFLICT DO NOTHING
                    RETURNING id
                    """
                ),
                values,
            )
            if job_run_id is None:
                existing = (
                    await connection.execute(
                        text(
                            """
                            SELECT id, task_type, tenant_id, course_id, lesson_id, material_id,
                                   material_version, correlation_id, status
                            FROM ai.job_run
                            WHERE job_id = :job_id AND idempotency_key = :idempotency_key
                            """
                        ),
                        values,
                    )
                ).mappings().one_or_none()
                expected = (
                    "MATERIAL_DELETE",
                    material.tenant_id,
                    material.course_id,
                    material.lesson_id,
                    material.material_id,
                    material.material_version,
                    material.correlation_id,
                )
                stored = None if existing is None else (
                    existing["task_type"],
                    existing["tenant_id"],
                    existing["course_id"],
                    existing["lesson_id"],
                    existing["material_id"],
                    existing["material_version"],
                    existing["correlation_id"],
                )
                if stored != expected:
                    raise ValueError("job identity was reused with a different material operation")
                if existing["status"] == "SUCCEEDED":
                    return 0
                job_run_id = existing["id"]

            newest_version = await connection.scalar(
                text(
                    """
                    SELECT max(material_version)
                    FROM ai.material_version
                    WHERE tenant_id = :tenant_id AND material_id = :material_id
                    """
                ),
                values,
            )
            if newest_version is not None and newest_version > material.material_version:
                raise StaleMaterialVersionError(
                    "delete operation is older than the stored material version"
                )
            result = await connection.execute(
                text(
                    "DELETE FROM ai.material_version "
                    "WHERE tenant_id = :tenant_id AND material_id = :material_id"
                ),
                values,
            )
            await connection.execute(
                text(
                    """
                    UPDATE ai.job_run
                    SET status = 'SUCCEEDED', ended_at = now(), updated_at = now()
                    WHERE id = :job_run_id
                    """
                ),
                {"job_run_id": job_run_id},
            )
            return result.rowcount


def _vector_literal(values: Sequence[float]) -> str:
    return "[" + ",".join(format(float(value), ".9g") for value in values) + "]"


def _normalize_vector(values: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(float(value) ** 2 for value in values))
    if not math.isfinite(norm) or norm == 0:
        raise ValueError("embedding must be a finite non-zero vector")
    return [float(value) / norm for value in values]


async def _lock_material(connection, tenant_id: str, material_id: int) -> None:
    await connection.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:material_key, 0))"),
        {"material_key": f"{tenant_id}:{material_id}"},
    )
