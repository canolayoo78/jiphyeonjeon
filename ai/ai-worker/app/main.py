import asyncio
import logging
import signal
from collections.abc import Awaitable

import uvicorn

from app.config import Settings, load_settings
from app.logging_config import configure_logging
from app.management import create_management_app
from app.runtime import WorkerState
from app.wiring import build_worker_runtime

logger = logging.getLogger(__name__)


def make_stop_handler(stop_event: asyncio.Event, server: uvicorn.Server):
    def request_stop() -> None:
        logger.info("ai-worker stop requested", extra={"event": "service.stop_requested"})
        stop_event.set()
        server.should_exit = True

    return request_stop


def register_signal_handlers(loop: asyncio.AbstractEventLoop, request_stop) -> None:
    for signal_name in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(signal_name, request_stop)
        except (NotImplementedError, RuntimeError):
            pass


async def _observe_failure(
    awaitable: Awaitable[object],
    failures: list[BaseException],
) -> object:
    try:
        return await awaitable
    except asyncio.CancelledError:
        raise
    except BaseException as exc:
        if not failures:
            failures.append(exc)
        raise


async def _stop_service_tasks(
    tasks: set[asyncio.Task[object]],
    *,
    timeout_seconds: float,
) -> None:
    _, pending = await asyncio.wait(tasks, timeout=timeout_seconds)
    if pending:
        logger.error(
            "ai-worker shutdown deadline exceeded",
            extra={
                "event": "service.shutdown_timeout",
                "error_code": "WORKER_SHUTDOWN_TIMEOUT",
            },
        )
        for task in pending:
            task.cancel()

        # Give cooperative coroutines one scheduling turn to observe cancellation, but do not
        # add an unbounded gather after the configured deadline. A task that suppresses
        # cancellation is left for Docker's process-level stop grace and eventual SIGKILL.
        await asyncio.sleep(0)
        for task in pending:
            task.add_done_callback(_consume_task_result)

        # Cancelling an awaiter around asyncio.to_thread cannot stop an active CUDA
        # inference thread. The container stop grace followed by SIGKILL remains the
        # hard process-level deadline for that case.
    else:
        await asyncio.gather(*tasks, return_exceptions=True)


def _consume_task_result(task: asyncio.Task[object]) -> None:
    try:
        task.result()
    except BaseException:
        pass


async def run_worker(settings: Settings) -> None:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    state = WorkerState()
    runtime = build_worker_runtime(settings, state)
    management_app = create_management_app(state)
    server = uvicorn.Server(
        uvicorn.Config(
            management_app,
            host=settings.management_host,
            port=settings.management_port,
            log_config=None,
            timeout_graceful_shutdown=settings.shutdown_timeout_seconds,
        )
    )
    request_stop = make_stop_handler(stop_event, server)
    register_signal_handlers(loop, request_stop)

    failures: list[BaseException] = []
    runtime_task = asyncio.create_task(
        _observe_failure(runtime.run(stop_event), failures),
        name="material-worker-runtime",
    )
    server_task = asyncio.create_task(
        _observe_failure(server.serve(), failures),
        name="worker-management-server",
    )
    service_tasks = {runtime_task, server_task}
    shutdown_requested_task = asyncio.create_task(
        stop_event.wait(),
        name="worker-shutdown-request",
    )
    wait_failure: BaseException | None = None
    try:
        await asyncio.wait(
            service_tasks | {shutdown_requested_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
    except BaseException as exc:
        wait_failure = exc
    finally:
        stop_event.set()
        server.should_exit = True
        shutdown_requested_task.cancel()
        await asyncio.gather(shutdown_requested_task, return_exceptions=True)
        await _stop_service_tasks(
            service_tasks,
            timeout_seconds=settings.shutdown_timeout_seconds,
        )

    if failures:
        raise failures[0]
    if wait_failure is not None:
        raise wait_failure


def run() -> None:
    settings = load_settings()
    configure_logging("ai-worker", settings.log_level)
    logger.info(
        "ai-worker starting",
        extra={"event": "service.starting", "worker_id": settings.instance_id},
    )
    asyncio.run(run_worker(settings))


if __name__ == "__main__":
    run()
