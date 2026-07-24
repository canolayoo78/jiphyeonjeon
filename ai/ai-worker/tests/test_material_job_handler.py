import json

from app.adapters.rabbitmq import RabbitMaterialConsumer
from app.consumers import MaterialJobHandler


BODY = json.dumps(
    {
        "contractVersion": "1",
        "jobId": "job-1",
        "idempotencyKey": "key-1",
        "taskType": "MATERIAL_INDEX",
        "tenantId": "tenant-1",
        "courseId": 1,
        "lessonId": 2,
        "materialId": 3,
        "materialVersion": 1,
        "inputRef": {"bucket": "materials", "objectKey": "one/v1.pptx"},
        "correlationId": "correlation-1",
    }
).encode()


class Processor:
    def __init__(self, calls, error=None):
        self.calls = calls
        self.error = error

    async def execute(self, job):
        self.calls.append("process")
        if self.error:
            raise self.error


class Callback:
    def __init__(self, calls, success_error=None):
        self.calls = calls
        self.success_error = success_error

    async def report_success(self, job):
        self.calls.append("callback.success")
        if self.success_error:
            raise self.success_error

    async def report_failure(self, job, **error):
        self.calls.append("callback.failure")


class Message:
    body = BODY
    headers = {}
    correlation_id = "correlation-1"

    def __init__(self, calls):
        self.calls = calls
        self.rejected = None

    async def ack(self):
        self.calls.append("ack")

    async def reject(self, requeue):
        self.calls.append("reject")
        self.rejected = requeue

    async def nack(self, requeue):
        self.calls.append("nack")


class RetryExchange:
    def __init__(self, calls):
        self.calls = calls

    async def publish(self, message, **kwargs):
        self.calls.append("retry.publish")


async def test_success_callback_happens_before_ack() -> None:
    calls = []
    handler = MaterialJobHandler(Processor(calls), Callback(calls))
    consumer = RabbitMaterialConsumer("amqp://", handler)

    await consumer._handle_message(Message(calls))

    assert calls == ["process", "callback.success", "ack"]


async def test_permanent_processing_failure_callbacks_then_dead_letters() -> None:
    calls = []
    handler = MaterialJobHandler(Processor(calls, ValueError("invalid")), Callback(calls))
    consumer = RabbitMaterialConsumer("amqp://", handler)

    await consumer._handle_message(Message(calls))

    assert calls == ["process", "callback.failure", "reject"]


async def test_success_callback_failure_retries_without_failed_callback() -> None:
    calls = []
    handler = MaterialJobHandler(
        Processor(calls), Callback(calls, success_error=RuntimeError("spring unavailable"))
    )
    consumer = RabbitMaterialConsumer("amqp://", handler)
    consumer._retry_exchange = RetryExchange(calls)

    await consumer._handle_message(Message(calls))

    assert calls == ["process", "callback.success", "retry.publish", "ack"]
