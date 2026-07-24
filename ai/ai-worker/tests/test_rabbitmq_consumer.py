import asyncio
from types import SimpleNamespace

from app.adapters.rabbitmq import RETRY_HEADER, RabbitMaterialConsumer
from app.consumers import CallbackDeliveryError, PermanentJobError


class Handler:
    def __init__(self, error=None):
        self.error = error
        self.exhausted = []

    async def handle(self, body):
        if self.error:
            raise self.error

    async def report_retry_exhausted(self, body, error):
        if isinstance(error, CallbackDeliveryError):
            return
        self.exhausted.append((body, error))


class Message:
    def __init__(self, headers=None):
        self.body = b"{}"
        self.headers = headers or {}
        self.correlation_id = "correlation"
        self.acked = False
        self.rejected = None
        self.nacked = None

    async def ack(self):
        self.acked = True

    async def reject(self, requeue):
        self.rejected = requeue

    async def nack(self, requeue):
        self.nacked = requeue


class Exchange:
    def __init__(self):
        self.published = []

    async def publish(self, message, **kwargs):
        self.published.append((message, kwargs))


async def test_success_acks_and_permanent_failure_dead_letters() -> None:
    successful = RabbitMaterialConsumer("amqp://", Handler())
    message = Message()
    await successful._handle_message(message)
    assert message.acked

    failed = RabbitMaterialConsumer("amqp://", Handler(PermanentJobError("bad")))
    message = Message()
    await failed._handle_message(message)
    assert message.rejected is False


async def test_transient_failure_publishes_retry_before_ack() -> None:
    consumer = RabbitMaterialConsumer("amqp://", Handler(RuntimeError("temporary")))
    consumer._retry_exchange = Exchange()
    message = Message()

    await consumer._handle_message(message)

    published = consumer._retry_exchange.published[0][0]
    assert published.headers[RETRY_HEADER] == 1
    assert message.acked


async def test_exhausted_failure_reports_then_dead_letters() -> None:
    handler = Handler(RuntimeError("temporary"))
    consumer = RabbitMaterialConsumer("amqp://", handler, retry_limit=3)
    consumer._retry_exchange = SimpleNamespace()
    message = Message({RETRY_HEADER: 3})

    await consumer._handle_message(message)

    assert len(handler.exhausted) == 1
    assert message.rejected is False


async def test_exhausted_callback_failure_does_not_overwrite_success_with_failed() -> None:
    handler = Handler(CallbackDeliveryError("spring unavailable"))
    consumer = RabbitMaterialConsumer("amqp://", handler, retry_limit=3)
    message = Message({RETRY_HEADER: 3})

    await consumer._handle_message(message)

    assert handler.exhausted == []
    assert message.rejected is False


async def test_malformed_retry_header_dead_letters_without_requeue() -> None:
    consumer = RabbitMaterialConsumer("amqp://", Handler(RuntimeError("temporary")))
    message = Message({RETRY_HEADER: "not-a-number"})

    await consumer._handle_message(message)

    assert message.rejected is False
    assert message.acked is False


async def test_readiness_tracks_connection_loss_and_recovery() -> None:
    states = []
    connected = asyncio.Event()
    connected.set()
    stop_event = asyncio.Event()
    consumer = RabbitMaterialConsumer("amqp://", Handler(), on_ready=states.append)
    task = asyncio.create_task(
        consumer._monitor_readiness(SimpleNamespace(connected=connected), stop_event)
    )

    await asyncio.sleep(0)
    connected.clear()
    await asyncio.sleep(0.3)
    connected.set()
    await asyncio.sleep(0.3)
    stop_event.set()
    await task

    assert states == [True, False, True]
