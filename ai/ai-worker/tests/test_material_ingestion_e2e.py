import asyncio
import os
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID, uuid4

import aio_pika
import pytest
from alembic import command
from alembic.config import Config
from minio import Minio
from minio.error import S3Error
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.adapters.rabbitmq import (
    DEAD_QUEUE,
    MAIN_EXCHANGE,
    MAIN_QUEUE,
    MAIN_ROUTING_KEY,
    RETRY_QUEUE,
    RETRY_HEADER,
    declare_topology,
)
from app.config import Settings, load_settings
from app.domain import InputRef, MaterialJob, TaskType
from app.runtime import WorkerState
from app.wiring import build_worker_runtime


DATABASE_URL = os.getenv("AI_WORKER_TEST_DATABASE_URL")
RABBITMQ_URL = os.getenv("AI_WORKER_TEST_RABBITMQ_URL")
MINIO_ENDPOINT = os.getenv("AI_WORKER_TEST_MINIO_ENDPOINT")
PPTX_PATH = os.getenv("AI_WORKER_TEST_PPTX_PATH")
RUN_E2E = os.getenv("AI_WORKER_RUN_E2E") == "1"
COURSE_ID = UUID("11111111-1111-4111-8111-111111111111")
LESSON_ID = UUID("22222222-2222-4222-8222-222222222222")
MATERIAL_ID = UUID("33333333-3333-4333-8333-333333333333")
MISSING_MATERIAL_ID = UUID("99999999-9999-4999-8999-999999999999")

pytestmark = pytest.mark.skipif(
    not all((DATABASE_URL, RABBITMQ_URL, MINIO_ENDPOINT, PPTX_PATH, RUN_E2E)),
    reason="set the AI_WORKER_TEST_* variables and AI_WORKER_RUN_E2E=1",
)


class CallbackProbe:
    def __init__(self) -> None:
        self.events: asyncio.Queue[tuple[str, MaterialJob]] = asyncio.Queue()

    async def report_success(self, job: MaterialJob) -> None:
        await self.events.put(("SUCCEEDED", job))

    async def report_failure(self, job: MaterialJob, **error) -> None:
        await self.events.put(("FAILED", job))

    async def next(self, timeout: float = 30) -> tuple[str, MaterialJob]:
        return await asyncio.wait_for(self.events.get(), timeout=timeout)

    async def close(self) -> None:
        pass


class DeterministicEmbeddingModel:
    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        unit_vector = [1.0] + [0.0] * 1023
        return [unit_vector.copy() for _ in texts]


async def _publish(body: bytes) -> None:
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    try:
        channel = await connection.channel(publisher_confirms=True)
        exchange = await channel.get_exchange(MAIN_EXCHANGE)
        await exchange.publish(
            aio_pika.Message(
                body=body,
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ),
            routing_key=MAIN_ROUTING_KEY,
            mandatory=True,
        )
    finally:
        await connection.close()


async def _purge_test_queues() -> None:
    assert os.getenv("AI_WORKER_ALLOW_DESTRUCTIVE_TEST_BROKER") == "1"
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    try:
        channel = await connection.channel()
        await declare_topology(channel, retry_delay_ms=5_000)
        for queue_name in (MAIN_QUEUE, RETRY_QUEUE, DEAD_QUEUE):
            queue = await channel.get_queue(queue_name)
            await queue.purge()
    finally:
        await connection.close()


async def _next_dead_letter(timeout: float = 20) -> aio_pika.IncomingMessage:
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    try:
        channel = await connection.channel()
        queue = await channel.get_queue(DEAD_QUEUE)
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            message = await queue.get(fail=False)
            if message is not None:
                await message.ack()
                return message
            await asyncio.sleep(0.1)
        raise TimeoutError("dead letter was not received")
    finally:
        await connection.close()


@pytest.fixture
async def e2e_resources():
    assert DATABASE_URL and make_url(DATABASE_URL).database.endswith("_test")
    assert os.getenv("AI_WORKER_ALLOW_DESTRUCTIVE_TEST_DB") == "1"
    sync_url = DATABASE_URL.replace("+asyncpg", "+psycopg")
    sync_engine = create_engine(sync_url)
    original_database_url = os.environ.get("AI_WORKER_DATABASE_URL")
    migrated = False
    engine = None
    minio = None
    bucket = f"e4-integration-{uuid4().hex}"
    object_key = "materials/123/v1.pptx"
    with sync_engine.begin() as connection:
        assert connection.scalar(
            text("SELECT count(*) FROM pg_namespace WHERE nspname IN ('core', 'ai')")
        ) == 0
    try:
        os.environ["AI_WORKER_DATABASE_URL"] = DATABASE_URL
        load_settings.cache_clear()
        command.upgrade(Config("alembic.ini"), "head")
        migrated = True
        minio = Minio(
            MINIO_ENDPOINT,
            access_key="liveclass",
            secret_key="liveclass-minio",
            secure=False,
        )
        minio.make_bucket(bucket)
        minio.fput_object(
            bucket,
            object_key,
            str(Path(PPTX_PATH)),
            content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )
        engine = create_async_engine(DATABASE_URL)
        yield minio, bucket, object_key, engine
    finally:
        try:
            if engine is not None:
                await engine.dispose()
            if minio is not None:
                for stored in minio.list_objects(bucket, recursive=True):
                    minio.remove_object(bucket, stored.object_name)
                try:
                    minio.remove_bucket(bucket)
                except S3Error as exc:
                    if exc.code != "NoSuchBucket":
                        raise
        finally:
            try:
                if migrated:
                    command.downgrade(Config("alembic.ini"), "base")
            finally:
                if original_database_url is None:
                    os.environ.pop("AI_WORKER_DATABASE_URL", None)
                else:
                    os.environ["AI_WORKER_DATABASE_URL"] = original_database_url
                load_settings.cache_clear()
                sync_engine.dispose()


def _index_job(bucket: str, object_key: str) -> MaterialJob:
    return MaterialJob.model_validate(
        {
            "contractVersion": "1",
            "jobId": "e4-index-1",
            "idempotencyKey": "e4-material-123-v1-index",
            "taskType": "MATERIAL_INDEX",
            "tenantId": "e4-test",
            "courseId": str(COURSE_ID),
            "lessonId": str(LESSON_ID),
            "materialId": str(MATERIAL_ID),
            "materialVersion": 1,
            "inputRef": {"bucket": bucket, "objectKey": object_key},
            "correlationId": "e4-correlation-1",
        }
    )


def _worker_settings() -> Settings:
    return Settings(
        instance_id="e4-integration-test",
        database_url=DATABASE_URL,
        rabbitmq_url=RABBITMQ_URL,
        minio_endpoint=MINIO_ENDPOINT,
        minio_access_key="liveclass",
        minio_secret_key="liveclass-minio",
        status_callback_url="http://callback-probe.invalid/jobs/status",
        AI_CALLBACK_SECRET="s" * 32,
        embedding_revision="5617a9f",
    )


async def _wait_until_ready(state: WorkerState) -> None:
    async def wait() -> None:
        while not state.ready:
            await asyncio.sleep(0.01)

    await asyncio.wait_for(wait(), timeout=10)


async def _assert_happy_material_lifecycle(
    callback: CallbackProbe,
    minio: Minio,
    bucket: str,
    object_key: str,
    engine: AsyncEngine,
) -> None:
    job = _index_job(bucket, object_key)
    await _publish(job.model_dump_json(by_alias=True).encode())
    status, completed_job = await callback.next()

    assert status == "SUCCEEDED"
    assert completed_job.jobId == job.jobId
    async with engine.connect() as connection:
        stored = (
            await connection.execute(
                text(
                    """
                    SELECT mv.state, count(dc.id), min(vector_dims(ce.embedding)),
                           max(vector_dims(ce.embedding))
                    FROM ai.material_version mv
                    JOIN ai.document_chunk dc ON dc.material_version_id = mv.id
                    JOIN ai.chunk_embedding ce ON ce.chunk_id = dc.id
                    WHERE mv.tenant_id = 'e4-test' AND mv.material_id = :material_id
                    GROUP BY mv.state
                    """
                ),
                {"material_id": MATERIAL_ID},
            )
        ).one()
    assert stored[0] == "ACTIVE"
    assert stored[1] > 0
    assert stored[2:] == (1024, 1024)

    await _publish(job.model_dump_json().encode())
    duplicate_status, _ = await callback.next()
    assert duplicate_status == "SUCCEEDED"
    async with engine.connect() as connection:
        assert await connection.scalar(
            text("SELECT count(*) FROM ai.material_version WHERE tenant_id = 'e4-test'")
        ) == 1

    delete_job = job.model_copy(
        update={
            "jobId": "e4-delete-2",
            "idempotencyKey": "e4-material-123-v2-delete",
            "taskType": TaskType.DELETE,
            "materialVersion": 2,
            "correlationId": "e4-correlation-2",
        }
    )
    await _publish(delete_job.model_dump_json().encode())
    delete_status, _ = await callback.next()
    assert delete_status == "SUCCEEDED"
    with pytest.raises(S3Error):
        minio.stat_object(bucket, object_key)
    async with engine.connect() as connection:
        assert await connection.scalar(
            text("SELECT count(*) FROM ai.material_version WHERE tenant_id = 'e4-test'")
        ) == 0

    await _publish(delete_job.model_dump_json().encode())
    duplicate_delete_status, _ = await callback.next()
    assert duplicate_delete_status == "SUCCEEDED"


async def _assert_retry_and_dead_letter_delivery(
    callback: CallbackProbe, bucket: str, object_key: str
) -> None:
    poison = b"not-json"
    await _publish(poison)
    assert (await _next_dead_letter()).body == poison

    job = _index_job(bucket, object_key)
    missing_job = job.model_copy(
        update={
            "jobId": "e4-missing-3",
            "idempotencyKey": "e4-material-999-v1-index",
            "materialId": MISSING_MATERIAL_ID,
            "inputRef": InputRef(bucket=bucket, objectKey="materials/999/v1.pptx"),
            "correlationId": "e4-correlation-3",
        }
    )
    await _publish(missing_job.model_dump_json().encode())
    retry_status, retry_job = await callback.next()
    assert retry_status == "FAILED"
    assert retry_job.jobId == missing_job.jobId
    exhausted = await _next_dead_letter()
    assert exhausted.body == missing_job.model_dump_json().encode()
    assert exhausted.headers[RETRY_HEADER] == 3


async def test_material_lifecycle_and_delivery_failures_flow_through_real_infrastructure(
    e2e_resources,
    monkeypatch,
) -> None:
    minio, bucket, object_key, engine = e2e_resources

    callback = CallbackProbe()
    stop_event = asyncio.Event()
    state = WorkerState()
    monkeypatch.setattr("app.wiring.SpringResultCallback", lambda *args, **kwargs: callback)
    monkeypatch.setattr(
        "app.wiring.BgeM3EmbeddingModel",
        lambda *args, **kwargs: DeterministicEmbeddingModel(),
    )
    runtime = build_worker_runtime(_worker_settings(), state)
    await _purge_test_queues()
    runtime_task = asyncio.create_task(runtime.run(stop_event))
    try:
        await _wait_until_ready(state)

        await _assert_happy_material_lifecycle(callback, minio, bucket, object_key, engine)
        await _assert_retry_and_dead_letter_delivery(callback, bucket, object_key)
    finally:
        stop_event.set()
        await asyncio.wait_for(runtime_task, timeout=10)
