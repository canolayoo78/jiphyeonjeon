from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, IncomingMessage, Message

from app.consumers import PermanentJobError

logger = logging.getLogger(__name__)

MAIN_EXCHANGE = "ai.material.jobs"
MAIN_QUEUE = "ai.material.jobs"
MAIN_ROUTING_KEY = "material.job"
RETRY_EXCHANGE = "ai.material.retry"
RETRY_QUEUE = "ai.material.jobs.retry"
RETRY_ROUTING_KEY = "material.retry"
DEAD_EXCHANGE = "ai.material.dead"
DEAD_QUEUE = "ai.material.jobs.dlq"
DEAD_ROUTING_KEY = "material.dead"
RETRY_HEADER = "x-ai-retry-count"


class RabbitMaterialConsumer:
    def __init__(
        self,
        url: str,
        handler,
        *,
        retry_limit: int = 3,
        retry_delay_ms: int = 5_000,
        on_ready: Callable[[bool], None] | None = None,
    ) -> None:
        self._url = url
        self._handler = handler
        self._retry_limit = retry_limit
        self._retry_delay_ms = retry_delay_ms
        self._on_ready = on_ready or (lambda ready: None)
        self._retry_exchange = None

    async def run(self, stop_event: asyncio.Event) -> None:
        connection = await aio_pika.connect_robust(self._url)
        try:
            channel = await connection.channel(publisher_confirms=True)
            await channel.set_qos(prefetch_count=1)
            queue, retry = await declare_topology(channel, self._retry_delay_ms)
            self._retry_exchange = retry
            consumer_tag = await queue.consume(self._handle_message, no_ack=False)
            try:
                await self._monitor_readiness(connection, stop_event)
            finally:
                self._on_ready(False)
                await queue.cancel(consumer_tag)
        finally:
            await connection.close()

    async def _handle_message(self, message: IncomingMessage) -> None:
        try:
            await self._handler.handle(message.body)
        except PermanentJobError:
            await message.reject(requeue=False)
        except Exception as exc:
            try:
                retry_count = _retry_count(message.headers or {})
            except ValueError:
                await message.reject(requeue=False)
                return
            if retry_count >= self._retry_limit:
                try:
                    await self._handler.report_retry_exhausted(message.body, exc)
                except Exception:
                    logger.exception("failed to report exhausted material job")
                await message.reject(requeue=False)
                return
            if self._retry_exchange is None:
                await message.nack(requeue=True)
                return
            headers = dict(message.headers or {})
            headers[RETRY_HEADER] = retry_count + 1
            await self._retry_exchange.publish(
                Message(
                    body=message.body,
                    headers=headers,
                    content_type="application/json",
                    delivery_mode=DeliveryMode.PERSISTENT,
                    correlation_id=message.correlation_id,
                ),
                routing_key=RETRY_ROUTING_KEY,
                mandatory=True,
            )
            await message.ack()
        else:
            await message.ack()

    async def _monitor_readiness(self, connection, stop_event: asyncio.Event) -> None:
        previous: bool | None = None
        while not stop_event.is_set():
            ready = connection.connected.is_set()
            if ready != previous:
                self._on_ready(ready)
                previous = ready
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=0.25)
            except TimeoutError:
                pass


def _retry_count(headers: dict) -> int:
    raw_value = headers.get(RETRY_HEADER, 0)
    if isinstance(raw_value, bool):
        raise ValueError("invalid retry header")
    try:
        value = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid retry header") from exc
    if value < 0:
        raise ValueError("invalid retry header")
    return value


async def declare_topology(channel, retry_delay_ms: int):
    main = await channel.declare_exchange(MAIN_EXCHANGE, ExchangeType.DIRECT, durable=True)
    retry = await channel.declare_exchange(RETRY_EXCHANGE, ExchangeType.DIRECT, durable=True)
    dead = await channel.declare_exchange(DEAD_EXCHANGE, ExchangeType.DIRECT, durable=True)
    queue = await channel.declare_queue(
        MAIN_QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": DEAD_EXCHANGE,
            "x-dead-letter-routing-key": DEAD_ROUTING_KEY,
        },
    )
    retry_queue = await channel.declare_queue(
        RETRY_QUEUE,
        durable=True,
        arguments={
            "x-message-ttl": retry_delay_ms,
            "x-dead-letter-exchange": MAIN_EXCHANGE,
            "x-dead-letter-routing-key": MAIN_ROUTING_KEY,
        },
    )
    dead_queue = await channel.declare_queue(DEAD_QUEUE, durable=True)
    await queue.bind(main, MAIN_ROUTING_KEY)
    await retry_queue.bind(retry, RETRY_ROUTING_KEY)
    await dead_queue.bind(dead, DEAD_ROUTING_KEY)
    return queue, retry
