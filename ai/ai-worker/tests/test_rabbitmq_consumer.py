import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.adapters.rabbitmq import RETRY_HEADER, RabbitMaterialConsumer
from app.consumers import PermanentJobError


def handler(error: Exception | None = None):
    return SimpleNamespace(
        handle=AsyncMock(side_effect=error),
        report_retry_exhausted=AsyncMock(),
    )


def message(headers: dict | None = None):
    return SimpleNamespace(
        body=b"{}",
        headers=headers or {},
        correlation_id="correlation",
        ack=AsyncMock(),
        reject=AsyncMock(),
        nack=AsyncMock(),
    )


async def test_success_acks_only_after_handler_completes() -> None:
    events = []
    job_handler = handler()
    job_handler.handle.side_effect = lambda body: events.append("handled")
    consumer = RabbitMaterialConsumer("amqp://", job_handler)
    incoming = message()
    incoming.ack.side_effect = lambda: events.append("acked")

    await consumer._handle_message(incoming)

    assert events == ["handled", "acked"]
    incoming.ack.assert_awaited_once_with()
    incoming.reject.assert_not_awaited()


async def test_permanent_failure_dead_letters_without_retry() -> None:
    consumer = RabbitMaterialConsumer("amqp://", handler(PermanentJobError("bad")))
    incoming = message()

    await consumer._handle_message(incoming)

    incoming.reject.assert_awaited_once_with(requeue=False)
    incoming.ack.assert_not_awaited()


async def test_transient_failure_publishes_retry_before_ack() -> None:
    events = []
    consumer = RabbitMaterialConsumer("amqp://", handler(RuntimeError("temporary")))
    consumer._retry_exchange = SimpleNamespace(publish=AsyncMock())
    consumer._retry_exchange.publish.side_effect = lambda *args, **kwargs: events.append("retry")
    incoming = message()
    incoming.ack.side_effect = lambda: events.append("acked")

    await consumer._handle_message(incoming)

    assert events == ["retry", "acked"]
    published = consumer._retry_exchange.publish.await_args.args[0]
    assert published.headers[RETRY_HEADER] == 1
    consumer._retry_exchange.publish.assert_awaited_once()
    incoming.ack.assert_awaited_once_with()


async def test_exhausted_failure_reports_then_dead_letters() -> None:
    job_handler = handler(RuntimeError("temporary"))
    consumer = RabbitMaterialConsumer("amqp://", job_handler, retry_limit=3)
    incoming = message({RETRY_HEADER: 3})

    await consumer._handle_message(incoming)

    job_handler.report_retry_exhausted.assert_awaited_once()
    incoming.reject.assert_awaited_once_with(requeue=False)


async def test_malformed_retry_header_dead_letters_without_requeue() -> None:
    consumer = RabbitMaterialConsumer("amqp://", handler(RuntimeError("temporary")))
    incoming = message({RETRY_HEADER: "not-a-number"})

    await consumer._handle_message(incoming)

    incoming.reject.assert_awaited_once_with(requeue=False)
    incoming.ack.assert_not_awaited()


async def test_readiness_tracks_connection_loss_and_recovery() -> None:
    states = []
    connected = asyncio.Event()
    connected.set()
    stop_event = asyncio.Event()
    consumer = RabbitMaterialConsumer("amqp://", handler(), on_ready=states.append)
    task = asyncio.create_task(
        consumer._monitor_readiness(SimpleNamespace(connected=connected), stop_event)
    )

    async def wait_for_states(expected: list[bool]) -> None:
        async def wait() -> None:
            while states != expected:
                await asyncio.sleep(0.01)

        await asyncio.wait_for(wait(), timeout=1)

    await wait_for_states([True])
    connected.clear()
    await wait_for_states([True, False])
    connected.set()
    await wait_for_states([True, False, True])
    stop_event.set()
    await task

    assert states == [True, False, True]
