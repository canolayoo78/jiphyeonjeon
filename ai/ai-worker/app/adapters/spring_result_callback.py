from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

import httpx

from app.domain import MaterialJob


class SpringResultCallback:
    def __init__(
        self,
        url: str,
        secret: str,
        *,
        timeout_seconds: float = 3.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if len(secret.encode()) < 32:
            raise ValueError("callback secret must be at least 32 bytes")
        self._url = url
        self._secret = secret.encode()
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)
        self._owns_client = client is None

    async def report_success(self, job: MaterialJob) -> None:
        await self._report(job, "SUCCEEDED", None)

    async def report_failure(
        self, job: MaterialJob, *, code: str, message: str, retryable: bool
    ) -> None:
        await self._report(
            job,
            "FAILED",
            {"code": code, "message": message[:1000], "retryable": retryable},
        )

    async def _report(self, job: MaterialJob, status: str, error: dict | None) -> None:
        event_id = str(uuid5(NAMESPACE_URL, f"liveclass:{job.jobId}:{status}"))
        payload: dict[str, object] = {
            "contractVersion": "1",
            "eventId": event_id,
            "eventType": "AI_JOB_STATUS",
            "jobId": job.jobId,
            "lessonId": str(job.lessonId),
            "materialId": str(job.materialId),
            "materialVersion": job.materialVersion,
            "status": status,
            "occurredAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }
        if error is not None:
            payload["error"] = error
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
                "X-Correlation-Id": job.correlationId,
                "X-LiveClass-Timestamp": timestamp,
                "X-LiveClass-Signature": f"v1={signature}",
            },
        )
        response.raise_for_status()

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()
