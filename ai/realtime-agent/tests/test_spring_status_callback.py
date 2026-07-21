import hashlib
import hmac
import json

import httpx

from app.adapters.spring_status_callback import SpringStatusCallback
from app.jobs.lifecycle import LiveAgentError


async def test_posts_signed_camel_case_status_envelope(monkeypatch) -> None:
    request_seen: httpx.Request | None = None

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal request_seen
        request_seen = request
        return httpx.Response(204)

    monkeypatch.setattr("app.adapters.spring_status_callback.time.time", lambda: 1_700_000_000)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    callback = SpringStatusCallback(
        "https://spring.example/internal/v1/ai/live-agent-status",
        "callback-secret",
        "session-1",
        "job-1",
        "trace-1",
        client=client,
    )

    await callback.report(
        "FAILED", LiveAgentError("AUDIO_SOURCE_FAILED", "audio failed", True)
    )

    assert request_seen is not None
    payload = json.loads(request_seen.content)
    assert payload == {
        "eventId": payload["eventId"],
        "eventType": "LIVE_AGENT_STATUS",
        "sessionId": "session-1",
        "jobId": "job-1",
        "state": "FAILED",
        "occurredAt": payload["occurredAt"],
        "error": {
            "code": "AUDIO_SOURCE_FAILED",
            "message": "audio failed",
            "retryable": True,
        },
    }
    expected = hmac.new(
        b"callback-secret",
        b"1700000000." + request_seen.content,
        hashlib.sha256,
    ).hexdigest()
    assert request_seen.headers["X-LiveClass-Signature"] == f"v1={expected}"
    assert request_seen.headers["X-LiveClass-Timestamp"] == "1700000000"
    assert request_seen.headers["Idempotency-Key"] == payload["eventId"]
    assert request_seen.headers["X-Correlation-Id"] == "trace-1"
    await client.aclose()


async def test_http_failure_is_propagated() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _request: httpx.Response(503))
    )
    callback = SpringStatusCallback(
        "https://spring.example/internal/v1/ai/live-agent-status",
        "callback-secret",
        "session-1",
        "job-1",
        "trace-1",
        client=client,
    )

    try:
        await callback.report("ROOM_CONNECTED")
    except httpx.HTTPStatusError as exc:
        assert exc.response.status_code == 503
    else:
        raise AssertionError("callback failure must propagate")
    finally:
        await client.aclose()


async def test_rejects_invalid_error_and_state_combinations() -> None:
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda _request: httpx.Response(204)))
    callback = SpringStatusCallback(
        "https://spring.example/internal/v1/ai/live-agent-status",
        "callback-secret",
        "session-1",
        "job-1",
        "trace-1",
        client=client,
    )

    try:
        try:
            await callback.report("FAILED")
        except ValueError as exc:
            assert "requires error" in str(exc)
        else:
            raise AssertionError("FAILED without error must be rejected")

        try:
            await callback.report(
                "SUCCEEDED", LiveAgentError("INVALID", "must not be sent", False)
            )
        except ValueError as exc:
            assert "only allowed" in str(exc)
        else:
            raise AssertionError("non-FAILED state with error must be rejected")
    finally:
        await client.aclose()
