import asyncio

from app.main import make_stop_handler, register_signal_handlers


class FakeServer:
    should_exit = False


class FakeLoop:
    def __init__(self) -> None:
        self.handlers = []

    def add_signal_handler(self, signal_name, callback) -> None:
        self.handlers.append((signal_name, callback))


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
