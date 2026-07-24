import asyncio

from app.runtime import WorkerRuntime, WorkerState


async def test_worker_becomes_ready_and_stops_cleanly() -> None:
    state = WorkerState()
    runtime = WorkerRuntime(state)
    stop_event = asyncio.Event()

    task = asyncio.create_task(runtime.run(stop_event))
    await asyncio.sleep(0)
    assert state.ready is True

    stop_event.set()
    await task

    assert state.ready is False


async def test_worker_cancellation_clears_readiness() -> None:
    state = WorkerState()
    runtime = WorkerRuntime(state)
    task = asyncio.create_task(runtime.run(asyncio.Event()))
    await asyncio.sleep(0)

    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    assert state.ready is False


class Consumer:
    def __init__(self, state: WorkerState, error: Exception | None = None) -> None:
        self.state = state
        self.error = error

    async def run(self, stop_event: asyncio.Event) -> None:
        self.state.ready = True
        if self.error is not None:
            raise self.error
        await stop_event.wait()


async def test_consumer_controls_readiness_and_cleanup_runs() -> None:
    state = WorkerState()
    cleaned = False

    async def cleanup() -> None:
        nonlocal cleaned
        cleaned = True

    stop_event = asyncio.Event()
    runtime = WorkerRuntime(state, consumer=Consumer(state), cleanup=cleanup)
    task = asyncio.create_task(runtime.run(stop_event))
    await asyncio.sleep(0)
    assert state.ready is True

    stop_event.set()
    await task

    assert state.ready is False
    assert cleaned is True


async def test_consumer_failure_propagates_and_clears_readiness() -> None:
    state = WorkerState()
    runtime = WorkerRuntime(state, consumer=Consumer(state, RuntimeError("rabbit failed")))

    try:
        await runtime.run(asyncio.Event())
    except RuntimeError as exc:
        assert str(exc) == "rabbit failed"
    else:
        raise AssertionError("consumer failure must propagate")

    assert state.ready is False
