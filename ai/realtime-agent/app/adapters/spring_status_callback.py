from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import UTC, datetime
from uuid import uuid4

import httpx

from app.jobs.lifecycle import (
    LifecycleReporter,
    LiveAgentError,
    LiveAgentState,
    validate_status,
)


class SpringStatusCallback(LifecycleReporter):
    def __init__(
        self,
        url: str,
        secret: str,
        session_id: str,
        job_id: str,
        correlation_id: str,
        *,
        timeout_seconds: float = 3.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._url = url
        self._secret = secret.encode()
        self._session_id = session_id
        self._job_id = job_id
        self._correlation_id = correlation_id
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)
        self._owns_client = client is None

    async def report(
        self, state: LiveAgentState, error: LiveAgentError | None = None
    ) -> None:
        validate_status(state, error)
        event_id = str(uuid4())
        payload: dict[str, object] = {
            "eventId": event_id,
            "eventType": "LIVE_AGENT_STATUS",
            "sessionId": self._session_id,
            "jobId": self._job_id,
            "state": state,
            "occurredAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }
        if error is not None:
            payload["error"] = {
                "code": error.code,
                "message": error.message,
                "retryable": error.retryable,
            }
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        timestamp = str(int(time.time()))
        signature = hmac.new(
            self._secret, timestamp.encode() + b"." + body, hashlib.sha256
        ).hexdigest()
        response = await self._client.post(
            self._url,
            content=body,
            headers={
                "Content-Type": "application/json",
                "Idempotency-Key": event_id,
                "X-Correlation-Id": self._correlation_id,
                "X-LiveClass-Timestamp": timestamp,
                "X-LiveClass-Signature": f"v1={signature}",
            },
        )
        response.raise_for_status()

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()
