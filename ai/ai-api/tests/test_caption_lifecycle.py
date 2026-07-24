import asyncio
from threading import Event

from fastapi.testclient import TestClient

from app.adapters.redis_caption_consumer import CaptionConsumerState
from app.captions import CaptionContextStore, parse_caption_entry
from app.config import Settings
from app.main import create_app
from app.runtime import CaptionRuntime
from app.wiring import CaptionServices


class FakeCaptionConsumer:
    def __init__(self) -> None:
        self.started = Event()
        self.stopped = Event()

    async def run(self, stop_event: asyncio.Event) -> None:
        self.started.set()
        await stop_event.wait()
        self.stopped.set()


class FailingCaptionConsumer:
    async def run(self, stop_event: asyncio.Event) -> None:
        raise RuntimeError("consumer crashed")


class ObservableCaptionState(CaptionConsumerState):
    def __init__(self) -> None:
        super().__init__(connected=True, degraded=False)
        self.degraded_observed = Event()

    def mark_degraded(self, error_code: str) -> None:
        super().mark_degraded(error_code)
        self.degraded_observed.set()


def test_caption_consumer_follows_application_lifecycle() -> None:
    consumer = FakeCaptionConsumer()
    state = CaptionConsumerState(connected=True, degraded=False, lag=2, pending=1)
    store = CaptionContextStore()
    store.ingest(
        parse_caption_entry(
            {
                "eventId": "event-1",
                "type": "caption.delta",
                "contractVersion": "1",
                "sessionId": "session-1",
                "sttSessionId": "stt-1",
                "sequence": "1",
                "audioEndMs": "1000",
                "delta": " 문장",
            }
        )
    )
    services = CaptionServices(store=store, consumer=consumer, state=state)
    app = create_app(Settings(internal_token="x" * 32), caption_services=services)

    with TestClient(app) as client:
        assert consumer.started.wait(timeout=1)
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").status_code == 200
        metrics = client.get("/metrics").text
        assert "liveclass_caption_consumer_lag 2" in metrics
        assert "liveclass_caption_consumer_pending 1" in metrics
        assert "liveclass_caption_active_sessions 1" in metrics

    assert consumer.stopped.wait(timeout=1)


def test_unexpected_consumer_task_exit_is_observed_as_degraded() -> None:
    state = ObservableCaptionState()
    services = CaptionServices(
        store=CaptionContextStore(),
        consumer=FailingCaptionConsumer(),
        state=state,
    )
    app = create_app(Settings(internal_token="x" * 32), caption_services=services)

    with TestClient(app) as client:
        assert state.degraded_observed.wait(timeout=1)
        assert state.degraded is True
        assert state.last_error_code == "RuntimeError"
        assert client.get("/readyz").status_code == 200


def test_caption_runtime_shutdown_is_bounded_when_consumer_ignores_cancellation() -> None:
    async def scenario() -> None:
        started = asyncio.Event()
        release = asyncio.Event()
        completed = asyncio.Event()

        class CancellationIgnoringConsumer:
            async def run(self, stop_event: asyncio.Event) -> None:
                started.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    await release.wait()
                completed.set()

        runtime = CaptionRuntime(
            CancellationIgnoringConsumer(),
            CaptionConsumerState(),
            shutdown_timeout_seconds=0.01,
            cancel_grace_seconds=0.01,
        )
        runtime.start()
        await started.wait()
        started_at = asyncio.get_running_loop().time()
        await runtime.stop()

        assert asyncio.get_running_loop().time() - started_at < 0.2
        assert runtime.is_running is True
        release.set()
        await completed.wait()
        await runtime.stop()
        assert runtime.is_running is False

    asyncio.run(asyncio.wait_for(scenario(), timeout=2))
