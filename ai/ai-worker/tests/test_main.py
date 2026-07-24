import asyncio
import logging

import pytest

import app.main as main_module
from app.config import Settings
from app.main import make_stop_handler, register_signal_handlers


class FakeServer:
    should_exit = False


class FakeLoop:
    def __init__(self) -> None:
        self.handlers = []

    def add_signal_handler(self, signal_name, callback) -> None:
        self.handlers.append((signal_name, callback))


class FakeRuntime:
    def __init__(
        self,
        *,
        failure: BaseException | None = None,
        ignore_shutdown: bool = False,
        suppress_cancellation: bool = False,
    ) -> None:
        self.failure = failure
        self.ignore_shutdown = ignore_shutdown
        self.suppress_cancellation = suppress_cancellation
        self.started = asyncio.Event()
        self.stopped = asyncio.Event()
        self.cancelled = asyncio.Event()
        self.release = asyncio.Event()

    async def run(self, stop_event: asyncio.Event) -> None:
        self.started.set()
        try:
            if self.failure is not None:
                raise self.failure
            if self.ignore_shutdown:
                await asyncio.Event().wait()
            else:
                await stop_event.wait()
        except asyncio.CancelledError:
            self.cancelled.set()
            if self.suppress_cancellation:
                await self.release.wait()
                return
            raise
        finally:
            self.stopped.set()


def worker_settings(*, shutdown_timeout_seconds: float = 0.2) -> Settings:
    return Settings.model_construct(
        management_host="127.0.0.1",
        management_port=8011,
        shutdown_timeout_seconds=shutdown_timeout_seconds,
    )


def install_worker_fakes(
    monkeypatch,
    runtime: FakeRuntime,
    *,
    ignore_server_shutdown: bool = False,
):
    handlers = []

    class FakeUvicornServer:
        instance = None

        def __init__(self, config) -> None:
            self.config = config
            self.should_exit = False
            self.started = asyncio.Event()
            self.stopped = asyncio.Event()
            self.cancelled = asyncio.Event()
            type(self).instance = self

        async def serve(self) -> None:
            self.started.set()
            try:
                if ignore_server_shutdown:
                    await asyncio.Event().wait()
                else:
                    while not self.should_exit:
                        await asyncio.sleep(0)
            except asyncio.CancelledError:
                self.cancelled.set()
                raise
            finally:
                self.stopped.set()

    monkeypatch.setattr(main_module, "build_worker_runtime", lambda settings, state: runtime)
    monkeypatch.setattr(main_module, "create_management_app", lambda state: object())
    monkeypatch.setattr(main_module.uvicorn, "Server", FakeUvicornServer)
    monkeypatch.setattr(
        main_module,
        "register_signal_handlers",
        lambda loop, request_stop: handlers.append(request_stop),
    )
    return FakeUvicornServer, handlers


def test_stop_handler_requests_worker_and_management_shutdown() -> None:
    stop_event = asyncio.Event()
    server = FakeServer()

    make_stop_handler(stop_event, server)()

    assert stop_event.is_set()
    assert server.should_exit is True


def test_registers_sigint_and_sigterm_handlers() -> None:
    loop = FakeLoop()

    register_signal_handlers(loop, lambda: None)

    assert len(loop.handlers) == 2


async def test_sigterm_stops_runtime_and_management_server(monkeypatch) -> None:
    runtime = FakeRuntime()
    server_type, handlers = install_worker_fakes(monkeypatch, runtime)
    settings = worker_settings()

    worker_task = asyncio.create_task(main_module.run_worker(settings))
    await asyncio.wait_for(runtime.started.wait(), timeout=1)
    server = server_type.instance
    assert server is not None
    await asyncio.wait_for(server.started.wait(), timeout=1)

    handlers[0]()
    await asyncio.wait_for(worker_task, timeout=1)

    assert runtime.stopped.is_set()
    assert server.stopped.is_set()
    assert server.config.timeout_graceful_shutdown == settings.shutdown_timeout_seconds


async def test_runtime_failure_is_re_raised_after_server_stops(monkeypatch) -> None:
    failure = RuntimeError("runtime failed")
    runtime = FakeRuntime(failure=failure)
    server_type, _ = install_worker_fakes(monkeypatch, runtime)

    with pytest.raises(RuntimeError) as captured:
        await asyncio.wait_for(main_module.run_worker(worker_settings()), timeout=1)

    server = server_type.instance
    assert server is not None
    assert server.stopped.is_set()
    assert captured.value is failure


async def test_shutdown_timeout_cancels_and_collects_pending_tasks(
    monkeypatch,
    caplog,
) -> None:
    runtime = FakeRuntime(ignore_shutdown=True)
    server_type, handlers = install_worker_fakes(
        monkeypatch,
        runtime,
        ignore_server_shutdown=True,
    )

    with caplog.at_level(logging.ERROR, logger="app.main"):
        worker_task = asyncio.create_task(
            main_module.run_worker(worker_settings(shutdown_timeout_seconds=0.01))
        )
        await asyncio.wait_for(runtime.started.wait(), timeout=1)
        server = server_type.instance
        assert server is not None
        await asyncio.wait_for(server.started.wait(), timeout=1)
        handlers[0]()
        await asyncio.wait_for(worker_task, timeout=1)

    assert runtime.cancelled.is_set()
    assert server.cancelled.is_set()
    assert any(
        getattr(record, "event", None) == "service.shutdown_timeout"
        and getattr(record, "error_code", None) == "WORKER_SHUTDOWN_TIMEOUT"
        for record in caplog.records
    )


async def test_shutdown_deadline_returns_when_runtime_suppresses_cancellation(monkeypatch) -> None:
    runtime = FakeRuntime(ignore_shutdown=True, suppress_cancellation=True)
    server_type, handlers = install_worker_fakes(monkeypatch, runtime)
    worker_task = asyncio.create_task(
        main_module.run_worker(worker_settings(shutdown_timeout_seconds=0.01))
    )
    await asyncio.wait_for(runtime.started.wait(), timeout=1)
    server = server_type.instance
    assert server is not None
    await asyncio.wait_for(server.started.wait(), timeout=1)

    handlers[0]()
    await asyncio.wait_for(worker_task, timeout=1)
    assert runtime.cancelled.is_set()

    runtime.release.set()
    await asyncio.wait_for(runtime.stopped.wait(), timeout=1)
