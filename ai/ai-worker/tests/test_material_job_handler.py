import json

import pytest

from app.consumers import CallbackDeliveryError, MaterialJobHandler, PermanentJobError
from app.domain import StaleMaterialVersionError


BODY = json.dumps(
    {
        "contractVersion": "1",
        "jobId": "job-1",
        "idempotencyKey": "key-1",
        "taskType": "MATERIAL_INDEX",
        "tenantId": "tenant-1",
        "courseId": "11111111-1111-4111-8111-111111111111",
        "lessonId": "22222222-2222-4222-8222-222222222222",
        "materialId": "33333333-3333-4333-8333-333333333333",
        "materialVersion": 1,
        "inputRef": {"bucket": "materials", "objectKey": "one/v1.pptx"},
        "correlationId": "correlation-1",
    }
).encode()


class Processor:
    def __init__(
        self,
        error: Exception | None = None,
        *,
        events: list[str] | None = None,
    ) -> None:
        self.error = error
        self.events = events
        self.jobs = []

    async def execute(self, job) -> None:
        if self.events is not None:
            self.events.append("process")
        self.jobs.append(job)
        if self.error is not None:
            raise self.error


class CallbackProbe:
    def __init__(
        self,
        success_error: Exception | None = None,
        *,
        events: list[str] | None = None,
    ) -> None:
        self.success_error = success_error
        self.events = events
        self.successes = []
        self.failures = []

    async def report_success(self, job) -> None:
        if self.events is not None:
            self.events.append("callback.success")
        self.successes.append(job)
        if self.success_error is not None:
            raise self.success_error

    async def report_failure(self, job, **error) -> None:
        self.failures.append((job, error))


async def test_success_reports_only_succeeded_callback() -> None:
    events = []
    processor = Processor(events=events)
    callback = CallbackProbe(events=events)

    await MaterialJobHandler(processor, callback).handle(BODY)

    assert processor.jobs == callback.successes
    assert callback.failures == []
    assert events == ["process", "callback.success"]


@pytest.mark.parametrize(
    ("error", "expected_code"),
    [
        (ValueError("invalid input"), "INVALID_MATERIAL_JOB"),
        (StaleMaterialVersionError("stale version"), "STALE_MATERIAL_VERSION"),
    ],
)
async def test_permanent_processing_error_reports_contract_failure(
    error: ValueError, expected_code: str
) -> None:
    callback = CallbackProbe()
    handler = MaterialJobHandler(Processor(error), callback)

    with pytest.raises(PermanentJobError, match=str(error)):
        await handler.handle(BODY)

    _, payload = callback.failures[0]
    assert payload == {"code": expected_code, "message": str(error), "retryable": False}
    assert callback.successes == []


async def test_success_callback_delivery_error_is_retryable_without_failed_callback() -> None:
    callback = CallbackProbe(RuntimeError("spring unavailable"))

    with pytest.raises(CallbackDeliveryError, match="success callback delivery failed"):
        await MaterialJobHandler(Processor(), callback).handle(BODY)

    assert len(callback.successes) == 1
    assert callback.failures == []


async def test_retry_exhaustion_reports_stable_failure_payload() -> None:
    callback = CallbackProbe()
    handler = MaterialJobHandler(Processor(), callback)

    await handler.report_retry_exhausted(BODY, RuntimeError("temporary"))

    _, payload = callback.failures[0]
    assert payload == {
        "code": "MATERIAL_JOB_RETRY_EXHAUSTED",
        "message": "material processing failed after bounded retries",
        "retryable": False,
    }


async def test_callback_delivery_exhaustion_does_not_overwrite_succeeded_status() -> None:
    callback = CallbackProbe()

    await MaterialJobHandler(Processor(), callback).report_retry_exhausted(
        BODY, CallbackDeliveryError("spring unavailable")
    )

    assert callback.failures == []


async def test_invalid_envelope_is_permanent_without_callback() -> None:
    callback = CallbackProbe()

    with pytest.raises(PermanentJobError, match="invalid material job envelope"):
        await MaterialJobHandler(Processor(), callback).handle(b"not-json")

    assert callback.successes == []
    assert callback.failures == []


@pytest.mark.parametrize("field_name", ["courseId", "lessonId", "materialId"])
@pytest.mark.parametrize("invalid_id", [1, "not-a-uuid"])
async def test_invalid_domain_id_is_permanent_without_callback(
    field_name: str, invalid_id: object
) -> None:
    callback = CallbackProbe()
    payload = json.loads(BODY)
    payload[field_name] = invalid_id

    with pytest.raises(PermanentJobError, match="invalid material job envelope"):
        await MaterialJobHandler(Processor(), callback).handle(json.dumps(payload).encode())

    assert callback.successes == []
    assert callback.failures == []
