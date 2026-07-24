import asyncio
import os
from dataclasses import replace

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from app.adapters.pgvector_index import PgvectorIndexRepository
from app.domain import ChunkRecord, StagedMaterial
from app.config import load_settings


DATABASE_URL = os.getenv("AI_WORKER_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="integration database is not configured")


def _material(version: int) -> StagedMaterial:
    return StagedMaterial(
        job_id=f"job-{version}",
        idempotency_key=f"material-123-v{version}",
        tenant_id="tenant-test",
        course_id=10,
        lesson_id=20,
        material_id=123,
        material_version=version,
        source_bucket="lecture-materials",
        source_object_key="lessons/20/materials/123.pptx",
        correlation_id=f"correlation-{version}",
        chunk_strategy="slide-v1",
        model_name="BAAI/bge-m3",
        model_revision="abcdef123456",
    )


def _chunk(value: float) -> ChunkRecord:
    return ChunkRecord(
        chunk_index=0,
        page=1,
        text="BGE-M3 integration chunk",
        content_hash=f"hash-{value}",
        embedding=[value] * 1024,
    )


@pytest.fixture(scope="module", autouse=True)
def migrate_database() -> None:
    assert DATABASE_URL is not None
    assert make_url(DATABASE_URL).database.endswith("_test"), "integration DB must end in _test"
    assert os.getenv("AI_WORKER_ALLOW_DESTRUCTIVE_TEST_DB") == "1", (
        "set AI_WORKER_ALLOW_DESTRUCTIVE_TEST_DB=1 for a disposable empty database"
    )
    setting_keys = (
        "AI_WORKER_DATABASE_URL",
        "AI_WORKER_INSTANCE_ID",
        "AI_WORKER_EMBEDDING_REVISION",
    )
    original_environment = {key: os.environ.get(key) for key in setting_keys}
    sync_engine = create_engine(DATABASE_URL.replace("+asyncpg", "+psycopg"))
    config = Config("alembic.ini")
    migration_started = False
    core_created = False
    try:
        with sync_engine.begin() as connection:
            occupied = connection.scalar(
                text(
                    """
                    SELECT count(*)
                    FROM pg_namespace
                    WHERE nspname IN ('core', 'ai')
                    """
                )
            )
            alembic_exists = connection.scalar(text("SELECT to_regclass('alembic_version')"))
            current_revision = None
            if alembic_exists is not None:
                current_revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
            assert occupied == 0 and current_revision is None, (
                "integration database must not contain core/ai schema or an active revision"
            )
            connection.execute(
                text(
                    """
                    DO $$ BEGIN
                      IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ai_app') THEN
                        CREATE ROLE ai_app NOLOGIN;
                      END IF;
                    END $$
                    """
                )
            )
            connection.execute(text("CREATE SCHEMA core"))
            core_created = True
            connection.execute(text("CREATE TABLE core.boundary_fixture (id bigint PRIMARY KEY)"))
            connection.execute(text("INSERT INTO core.boundary_fixture VALUES (1)"))
            connection.execute(text("GRANT USAGE, CREATE ON SCHEMA core TO ai_app"))
            connection.execute(
                text("GRANT SELECT, INSERT, UPDATE ON core.boundary_fixture TO ai_app")
            )
        os.environ["AI_WORKER_DATABASE_URL"] = DATABASE_URL
        os.environ["AI_WORKER_INSTANCE_ID"] = "integration-test"
        os.environ["AI_WORKER_EMBEDDING_REVISION"] = "abcdef123456"
        load_settings.cache_clear()
        command.upgrade(config, "head")
        migration_started = True
        yield
    finally:
        try:
            try:
                if migration_started:
                    command.downgrade(config, "base")
            finally:
                if core_created:
                    with sync_engine.begin() as connection:
                        connection.execute(text("DROP SCHEMA IF EXISTS core CASCADE"))
                sync_engine.dispose()
        finally:
            for key, value in original_environment.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            load_settings.cache_clear()


@pytest.mark.asyncio
async def test_shadow_version_activation_and_material_delete() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    repository = PgvectorIndexRepository(engine)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM ai.material_version WHERE tenant_id = 'tenant-test'")
            )
            await connection.execute(text("DELETE FROM ai.job_run WHERE tenant_id = 'tenant-test'"))

        version_one = await repository.stage(_material(1), [_chunk(0.1)])
        await repository.activate(version_one)
        version_two = await repository.stage(_material(2), [_chunk(0.2)])

        async with engine.connect() as connection:
            states = (
                await connection.execute(
                    text(
                        "SELECT material_version, state FROM ai.material_version "
                        "WHERE tenant_id = 'tenant-test' ORDER BY material_version"
                    )
                )
            ).all()
        assert states == [(1, "ACTIVE"), (2, "BUILDING")]

        await repository.activate(version_two)
        async with engine.connect() as connection:
            states = (
                await connection.execute(
                    text(
                        "SELECT material_version, state FROM ai.material_version "
                        "WHERE tenant_id = 'tenant-test' ORDER BY material_version"
                    )
                )
            ).all()
            embedding_dimensions = await connection.scalar(
                text(
                    "SELECT vector_dims(embedding) FROM ai.chunk_embedding ce "
                    "JOIN ai.document_chunk dc ON dc.id = ce.chunk_id "
                    "JOIN ai.material_version mv ON mv.id = dc.material_version_id "
                    "WHERE mv.id = :version_id"
                ),
                {"version_id": version_two},
            )
        assert states == [(1, "RETIRED"), (2, "ACTIVE")]
        assert embedding_dimensions == 1024

        deleted = replace(
            _material(3), job_id="job-delete-3", idempotency_key="material-123-v3-delete"
        )
        assert await repository.delete_job(deleted) == 2
        async with engine.connect() as connection:
            remaining = await connection.scalar(
                text("SELECT count(*) FROM ai.material_version WHERE tenant_id = 'tenant-test'")
            )
        assert remaining == 0
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_ai_runtime_role_cannot_write_core_schema() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            await connection.execute(text("SET LOCAL ROLE ai_app"))
            await connection.execute(
                text(
                    """
                    INSERT INTO ai.job_run (
                      job_id, idempotency_key, task_type, tenant_id, course_id, lesson_id,
                      material_id, material_version, status, correlation_id
                    ) VALUES (
                      'permission-job', 'permission-key', 'MATERIAL_DELETE', 'permission-test',
                      1, 1, 1, 1, 'RUNNING', 'permission-correlation'
                    )
                    """
                )
            )
            with pytest.raises(DBAPIError):
                await connection.execute(text("UPDATE core.boundary_fixture SET id = 2 WHERE id = 1"))
            await transaction.rollback()

        async with engine.connect() as connection:
            transaction = await connection.begin()
            await connection.execute(text("SET LOCAL ROLE ai_app"))
            with pytest.raises(DBAPIError):
                await connection.execute(text("CREATE TABLE ai.runtime_ddl_violation (id bigint)"))
            await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_stale_build_cannot_replace_newer_active_version() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    repository = PgvectorIndexRepository(engine)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM ai.material_version WHERE tenant_id = 'tenant-test'")
            )
            await connection.execute(text("DELETE FROM ai.job_run WHERE tenant_id = 'tenant-test'"))

        stale_version = await repository.stage(_material(3), [_chunk(0.3)])
        newer_version = await repository.stage(_material(4), [_chunk(0.4)])
        await repository.activate(newer_version)

        with pytest.raises(ValueError, match="newer or equal"):
            await repository.activate(stale_version)

        async with engine.connect() as connection:
            active_version = await connection.scalar(
                text(
                    "SELECT material_version FROM ai.material_version "
                    "WHERE tenant_id = 'tenant-test' AND state = 'ACTIVE'"
                )
            )
        assert active_version == 4
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_stage_rolls_back_all_rows_when_a_chunk_insert_fails() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    repository = PgvectorIndexRepository(engine)
    material = _material(5)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM ai.material_version WHERE tenant_id = 'tenant-test'")
            )
            await connection.execute(text("DELETE FROM ai.job_run WHERE tenant_id = 'tenant-test'"))

        with pytest.raises(DBAPIError):
            await repository.stage(material, [_chunk(0.5), _chunk(0.6)])

        async with engine.connect() as connection:
            job_count = await connection.scalar(
                text("SELECT count(*) FROM ai.job_run WHERE job_id = :job_id"),
                {"job_id": material.job_id},
            )
            version_count = await connection.scalar(
                text(
                    "SELECT count(*) FROM ai.material_version "
                    "WHERE tenant_id = :tenant_id AND material_version = :material_version"
                ),
                {
                    "tenant_id": material.tenant_id,
                    "material_version": material.material_version,
                },
            )
            model_count = await connection.scalar(
                text("SELECT count(*) FROM ai.model_run WHERE correlation_id = :correlation_id"),
                {"correlation_id": material.correlation_id},
            )
            chunk_count = await connection.scalar(
                text(
                    "SELECT count(*) FROM ai.document_chunk dc "
                    "JOIN ai.material_version mv ON mv.id = dc.material_version_id "
                    "WHERE mv.tenant_id = :tenant_id"
                ),
                {"tenant_id": material.tenant_id},
            )
        assert job_count == 0
        assert version_count == 0
        assert model_count == 0
        assert chunk_count == 0
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_stage_is_idempotent_and_normalizes_bge_m3_vector() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    repository = PgvectorIndexRepository(engine)
    material = _material(6)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM ai.material_version WHERE tenant_id = 'tenant-test'")
            )
            await connection.execute(text("DELETE FROM ai.job_run WHERE tenant_id = 'tenant-test'"))

        first = await repository.stage(material, [_chunk(0.2)])
        second = await repository.stage(material, [_chunk(0.2)])
        await repository.activate(first)
        await repository.activate(first)
        with pytest.raises(ValueError, match="reused"):
            await repository.stage(
                replace(material, source_object_key="lessons/20/materials/changed.pptx"),
                [_chunk(0.2)],
            )

        async with engine.connect() as connection:
            stored_vector = await connection.scalar(
                text(
                    "SELECT ce.embedding::text FROM ai.chunk_embedding ce "
                    "JOIN ai.document_chunk dc ON dc.id = ce.chunk_id "
                    "WHERE dc.material_version_id = :version_id"
                ),
                {"version_id": first},
            )
            job_count = await connection.scalar(
                text("SELECT count(*) FROM ai.job_run WHERE job_id = :job_id"),
                {"job_id": material.job_id},
            )
        assert first == second
        values = [float(value) for value in stored_vector.strip("[]").split(",")]
        assert sum(value**2 for value in values) ** 0.5 == pytest.approx(1.0, abs=1e-6)
        assert job_count == 1
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_delete_job_is_idempotent_and_records_terminal_status() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    repository = PgvectorIndexRepository(engine)
    indexed = _material(10)
    deleted = replace(
        _material(11),
        job_id="job-delete-11",
        idempotency_key="material-123-v11-delete",
    )
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM ai.material_version WHERE tenant_id = 'tenant-test'")
            )
            await connection.execute(text("DELETE FROM ai.job_run WHERE tenant_id = 'tenant-test'"))

        version_id = await repository.stage(indexed, [_chunk(0.2)])
        await repository.activate(version_id)

        assert await repository.delete_job(deleted) == 1
        assert await repository.delete_job(deleted) == 0

        async with engine.connect() as connection:
            status = await connection.scalar(
                text("SELECT status FROM ai.job_run WHERE job_id = :job_id"),
                {"job_id": deleted.job_id},
            )
        assert status == "SUCCEEDED"
    finally:
        await engine.dispose()


@pytest.mark.parametrize("dimensions", [1023, 1025])
@pytest.mark.asyncio
async def test_rejects_wrong_dimension_before_database_write(dimensions: int) -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    repository = PgvectorIndexRepository(engine)
    material = _material(7)
    wrong_chunk = ChunkRecord(0, 1, "wrong", "wrong-hash", [0.1] * dimensions)
    try:
        with pytest.raises(ValueError, match="1024"):
            await repository.stage(material, [wrong_chunk])
        async with engine.connect() as connection:
            job_count = await connection.scalar(
                text("SELECT count(*) FROM ai.job_run WHERE job_id = :job_id"),
                {"job_id": material.job_id},
            )
        assert job_count == 0
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_activation_keeps_only_highest_version_active() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    repository = PgvectorIndexRepository(engine)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM ai.material_version WHERE tenant_id = 'tenant-test'")
            )
            await connection.execute(text("DELETE FROM ai.job_run WHERE tenant_id = 'tenant-test'"))
        lower = await repository.stage(_material(8), [_chunk(0.8)])
        higher = await repository.stage(_material(9), [_chunk(0.9)])

        results = await asyncio.gather(
            repository.activate(lower), repository.activate(higher), return_exceptions=True
        )
        assert all(result is None or isinstance(result, ValueError) for result in results)
        assert sum(isinstance(result, ValueError) for result in results) <= 1

        async with engine.connect() as connection:
            active_versions = (
                await connection.execute(
                    text(
                        "SELECT material_version FROM ai.material_version "
                        "WHERE tenant_id = 'tenant-test' AND state = 'ACTIVE'"
                    )
                )
            ).scalars().all()
        assert active_versions == [9]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_stale_delete_cannot_remove_newer_index() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    repository = PgvectorIndexRepository(engine)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM ai.material_version WHERE tenant_id = 'tenant-test'")
            )
            await connection.execute(text("DELETE FROM ai.job_run WHERE tenant_id = 'tenant-test'"))
        version_id = await repository.stage(_material(10), [_chunk(1.0)])
        await repository.activate(version_id)

        stale_delete = replace(
            _material(9), job_id="job-delete-9", idempotency_key="material-123-v9-delete"
        )
        with pytest.raises(ValueError, match="older"):
            await repository.delete_job(stale_delete)

        async with engine.connect() as connection:
            active_version = await connection.scalar(
                text(
                    "SELECT material_version FROM ai.material_version "
                    "WHERE tenant_id = 'tenant-test' AND state = 'ACTIVE'"
                )
            )
        assert active_version == 10
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_completed_delete_blocks_equal_or_older_index_but_allows_newer() -> None:
    assert DATABASE_URL is not None
    engine = create_async_engine(DATABASE_URL)
    repository = PgvectorIndexRepository(engine)
    deleted = replace(
        _material(2), job_id="job-delete-2", idempotency_key="material-123-v2-delete"
    )
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM ai.material_version WHERE tenant_id = 'tenant-test'")
            )
            await connection.execute(text("DELETE FROM ai.job_run WHERE tenant_id = 'tenant-test'"))

        await repository.delete_job(deleted)
        with pytest.raises(ValueError, match="not newer"):
            await repository.stage(_material(1), [_chunk(0.1)])
        with pytest.raises(ValueError, match="not newer"):
            await repository.stage(_material(2), [_chunk(0.2)])

        newer = await repository.stage(_material(3), [_chunk(0.3)])
        await repository.activate(newer)
    finally:
        await engine.dispose()
