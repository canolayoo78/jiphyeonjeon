from pydantic import ValidationError

from app.application import ProcessMaterialJob
from app.domain import MaterialJob, StaleMaterialVersionError


class PermanentJobError(Exception):
    pass


class CallbackDeliveryError(Exception):
    pass


class MaterialJobHandler:
    def __init__(self, processor: ProcessMaterialJob, callback) -> None:
        self._processor = processor
        self._callback = callback

    async def handle(self, body: bytes) -> None:
        try:
            job = MaterialJob.model_validate_json(body)
        except ValidationError as exc:
            raise PermanentJobError("invalid material job envelope") from exc

        try:
            await self._processor.execute(job)
        except ValueError as exc:
            code = (
                "STALE_MATERIAL_VERSION"
                if isinstance(exc, StaleMaterialVersionError)
                else "INVALID_MATERIAL_JOB"
            )
            await self._callback.report_failure(
                job, code=code, message=str(exc), retryable=False
            )
            raise PermanentJobError(str(exc)) from exc
        try:
            await self._callback.report_success(job)
        except Exception as exc:
            raise CallbackDeliveryError("success callback delivery failed") from exc

    async def report_retry_exhausted(self, body: bytes, error: Exception) -> None:
        if isinstance(error, CallbackDeliveryError):
            return
        try:
            job = MaterialJob.model_validate_json(body)
        except ValidationError:
            return
        await self._callback.report_failure(
            job,
            code="MATERIAL_JOB_RETRY_EXHAUSTED",
            message="material processing failed after bounded retries",
            retryable=False,
        )
