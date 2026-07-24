import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger(__name__)


@dataclass
class WorkerState:
    ready: bool = False


class Consumer(Protocol):
    async def run(self, stop_event: asyncio.Event) -> None: ...


class WorkerRuntime:
    def __init__(
        self,
        state: WorkerState | None = None,
        *,
        consumer: Consumer | None = None,
        cleanup: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.state = state or WorkerState()
        self._consumer = consumer
        self._cleanup = cleanup

    async def run(self, stop_event: asyncio.Event) -> None:
        if self._consumer is None:
            self.state.ready = True
            logger.info("ai-worker ready", extra={"event": "service.ready"})
        try:
            if self._consumer is None:
                await stop_event.wait()
            else:
                await self._consumer.run(stop_event)
        finally:
            self.state.ready = False
            if self._cleanup is not None:
                await self._cleanup()
            logger.info("ai-worker stopped", extra={"event": "service.stopped"})
