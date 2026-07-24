import hashlib
import hmac
import json
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator, FormatChecker

from app.adapters.spring_result_callback import SpringResultCallback
from app.domain import MaterialJob


STATUS_SCHEMA = json.loads(
    (Path(__file__).parents[2] / "contracts/schemas/ai-job-status.schema.json").read_text(
        encoding="utf-8"
    )
)
STATUS_VALIDATOR = Draft202012Validator(STATUS_SCHEMA, format_checker=FormatChecker())


def job() -> MaterialJob:
    return MaterialJob.model_validate(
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
            "inputRef": {"bucket": "materials", "objectKey": "one.pptx"},
            "correlationId": "correlation-1",
        }
    )


async def test_callback_uses_contract_body_stable_id_and_hmac(monkeypatch) -> None:
    requests = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(204)

    monkeypatch.setattr("app.adapters.spring_result_callback.time.time", lambda: 1_700_000_000)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    callback = SpringResultCallback("https://spring/jobs", "s" * 32, client=client)

    await callback.report_success(job())
    await callback.report_success(job())

    first, second = requests
    payload = json.loads(first.content)
    STATUS_VALIDATOR.validate(payload)
    assert payload["status"] == "SUCCEEDED"
    assert payload["lessonId"] == "22222222-2222-4222-8222-222222222222"
    assert payload["materialId"] == "33333333-3333-4333-8333-333333333333"
    assert "error" not in payload
    assert first.headers["Idempotency-Key"] == payload["eventId"]
    assert first.headers["Idempotency-Key"] == second.headers["Idempotency-Key"]
    assert first.headers["X-Correlation-Id"] == "correlation-1"
    assert first.headers["X-LiveClass-Timestamp"] == "1700000000"
    digest = hmac.new(b"s" * 32, b"1700000000." + first.content, hashlib.sha256).hexdigest()
    assert first.headers["X-LiveClass-Signature"] == f"v1={digest}"


async def test_failure_callback_contains_only_contract_error() -> None:
    request_seen = None

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_seen
        request_seen = request
        return httpx.Response(200)

    callback = SpringResultCallback(
        "https://spring/jobs", "s" * 32, client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )

    await callback.report_failure(job(), code="INVALID_PPTX", message="broken", retryable=False)

    payload = json.loads(request_seen.content)
    STATUS_VALIDATOR.validate(payload)
    assert payload["error"] == {
        "code": "INVALID_PPTX",
        "message": "broken",
        "retryable": False,
    }
