import asyncio
from unittest.mock import AsyncMock

import pytest

from app.runtime import WorkerRuntime, WorkerState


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
    cleanup = AsyncMock()
    runtime = WorkerRuntime(
        state,
        consumer=Consumer(state, RuntimeError("rabbit failed")),
        cleanup=cleanup,
    )

    with pytest.raises(RuntimeError, match="rabbit failed"):
        await runtime.run(asyncio.Event())

    assert state.ready is False
    cleanup.assert_awaited_once_with()


async def test_cancellation_clears_readiness_and_runs_cleanup() -> None:
    state = WorkerState()
    cleanup = AsyncMock()
    runtime = WorkerRuntime(state, consumer=Consumer(state), cleanup=cleanup)
    task = asyncio.create_task(runtime.run(asyncio.Event()))
    await asyncio.sleep(0)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert state.ready is False
    cleanup.assert_awaited_once_with()
