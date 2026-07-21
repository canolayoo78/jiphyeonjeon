from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

LiveAgentState = Literal[
    "ROOM_CONNECTED",
    "WAITING_INSTRUCTOR",
    "MIC_SUBSCRIBED",
    "STT_RUNNING",
    "STOPPING",
    "SUCCEEDED",
    "FAILED",
]


@dataclass(frozen=True, slots=True)
class LiveAgentError:
    code: str
    message: str
    retryable: bool


class LifecycleFailure(RuntimeError):
    error_code = "AGENT_INTERNAL_ERROR"
    public_message = "realtime-agent execution failed"
    retryable = False


class LifecycleReporter(Protocol):
    async def report(
        self, state: LiveAgentState, error: LiveAgentError | None = None
    ) -> None: ...

    async def close(self) -> None: ...


class DisabledLifecycleReporter:
    async def report(
        self, state: LiveAgentState, error: LiveAgentError | None = None
    ) -> None:
        validate_status(state, error)

    async def close(self) -> None:
        pass


def classify_failure(error: BaseException) -> LiveAgentError:
    if isinstance(error, LifecycleFailure):
        return LiveAgentError(error.error_code, error.public_message, error.retryable)
    return LiveAgentError("AGENT_INTERNAL_ERROR", "realtime-agent execution failed", False)


def validate_status(state: LiveAgentState, error: LiveAgentError | None) -> None:
    if state == "FAILED" and error is None:
        raise ValueError("FAILED lifecycle state requires error")
    if state != "FAILED" and error is not None:
        raise ValueError("error is only allowed for FAILED lifecycle state")
