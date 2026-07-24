from minio import Minio
from sqlalchemy.ext.asyncio import create_async_engine

from app.adapters.bge_m3_embedding import BgeM3EmbeddingModel
from app.adapters.minio_asset_reader import MinioAssetStore
from app.adapters.pgvector_index import PgvectorIndexRepository
from app.adapters.rabbitmq import RabbitMaterialConsumer
from app.adapters.spring_result_callback import SpringResultCallback
from app.application import ProcessMaterialJob
from app.config import Settings
from app.consumers import MaterialJobHandler
from app.ingestion import PptxValidationLimits
from app.runtime import WorkerRuntime, WorkerState


def build_worker_runtime(settings: Settings, state: WorkerState) -> WorkerRuntime:
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    callback = SpringResultCallback(
        settings.status_callback_url,
        settings.callback_secret,
        timeout_seconds=settings.callback_timeout_seconds,
    )
    assets = MinioAssetStore(
        Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        ),
        source_max_bytes=settings.source_max_bytes,
    )
    processor = ProcessMaterialJob(
        assets,
        BgeM3EmbeddingModel(
            settings.embedding_model,
            settings.embedding_revision,
            device=settings.embedding_device,
            batch_size=settings.embedding_batch_size,
        ),
        PgvectorIndexRepository(engine),
        model_name=settings.embedding_model,
        model_revision=settings.embedding_revision,
        validation_limits=PptxValidationLimits(
            source_max_bytes=settings.source_max_bytes,
            uncompressed_max_bytes=settings.pptx_max_uncompressed_bytes,
            entry_max_count=settings.pptx_max_entries,
        ),
        chunk_max_chars=settings.chunk_max_chars,
    )
    handler = MaterialJobHandler(processor, callback)
    consumer = RabbitMaterialConsumer(
        settings.rabbitmq_url,
        handler,
        retry_limit=settings.retry_limit,
        retry_delay_ms=settings.retry_delay_ms,
        on_ready=lambda ready: setattr(state, "ready", ready),
    )

    async def cleanup() -> None:
        await callback.close()
        await engine.dispose()

    return WorkerRuntime(state, consumer=consumer, cleanup=cleanup)
