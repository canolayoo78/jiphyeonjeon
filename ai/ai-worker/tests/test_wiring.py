from app.config import Settings
from app.runtime import WorkerState
from app.wiring import build_worker_runtime


async def test_worker_wiring_passes_embedding_runtime_settings(monkeypatch) -> None:
    captured = {}

    def make_embedding_model(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return object()

    monkeypatch.setattr("app.wiring.BgeM3EmbeddingModel", make_embedding_model)
    settings = Settings(
        instance_id="wiring-test",
        database_url="postgresql+asyncpg://ai:secret@localhost/liveclass",
        rabbitmq_url="amqp://guest:guest@localhost/",
        minio_endpoint="localhost:9000",
        minio_access_key="minio",
        minio_secret_key="minio-secret",
        status_callback_url="http://localhost:8080/internal/v1/ai/jobs/status",
        AI_CALLBACK_SECRET="s" * 32,
        embedding_revision="abcdef123456",
        embedding_device="cuda:2",
        embedding_batch_size=7,
    )
    runtime = build_worker_runtime(settings, WorkerState())
    try:
        assert captured == {
            "args": (settings.embedding_model, settings.embedding_revision),
            "kwargs": {
                "device": "cuda:2",
                "batch_size": 7,
            },
        }
    finally:
        assert runtime._cleanup is not None
        await runtime._cleanup()
