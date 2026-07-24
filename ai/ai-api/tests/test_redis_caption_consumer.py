import asyncio
import json
import os
from collections import deque
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest
from redis.asyncio import Redis
from redis.exceptions import ResponseError

from app.adapters.redis_caption_consumer import (
    CAPTION_CONSUMER_GROUP,
    CaptionConsumerState,
    RedisCaptionConsumer,
)
from app.captions import CaptionContextStore, parse_caption_entry


CONTRACTS_DIR = Path(__file__).parents[2] / "contracts"


class FakeRedis:
    def __init__(
        self,
        reads: list[list] | None = None,
        pending_entries: list[dict] | None = None,
        stream_entries: dict[str, tuple[str, dict[str, str]]] | None = None,
        ack_results: list[object] | None = None,
    ) -> None:
        self.reads = deque(reads or [])
        self.pending_entries = list(pending_entries or [])
        self.stream_entries = dict(stream_entries or {})
        self.group_calls: list[tuple] = []
        self.read_calls: list[dict[str, str]] = []
        self.pending_range_calls: list[str | None] = []
        self.ack_results = deque(ack_results or [])
        self.acked: list[str] = []
        self.closed = False

    async def ping(self):
        return True

    async def xgroup_create(self, name, groupname, id, *, mkstream):
        self.group_calls.append((name, groupname, id, mkstream))

    async def xreadgroup(self, groupname, consumername, streams, *, count, block=None):
        self.read_calls.append(dict(streams))
        return self.reads.popleft() if self.reads else []

    async def xack(self, name, groupname, *ids):
        result = self.ack_results.popleft() if self.ack_results else len(ids)
        if isinstance(result, BaseException):
            raise result
        if int(result) > 0:
            self.acked.extend(ids)
        return int(result)

    async def xinfo_groups(self, name):
        return [{"name": CAPTION_CONSUMER_GROUP, "lag": 3}]

    async def xpending(self, name, groupname):
        return {"pending": 2}

    async def xpending_range(self, name, groupname, min, max, count, consumername=None):
        self.pending_range_calls.append(consumername)
        acked = set(self.acked)
        return [entry for entry in self.pending_entries if entry["message_id"] not in acked][:count]

    async def xrange(self, name, min="-", max="+", count=None):
        entry = self.stream_entries.get(min)
        if entry is None or max != min:
            return []
        return [entry]

    async def aclose(self):
        self.closed = True


def _fixture(name: str) -> dict[str, str]:
    return json.loads((CONTRACTS_DIR / "fixtures" / name).read_text(encoding="utf-8"))


def _consumer(fake: FakeRedis, handler, state=None) -> RedisCaptionConsumer:
    return RedisCaptionConsumer(
        "redis://unused",
        "ai-api-test",
        handler,
        state=state,
        client_factory=lambda: fake,
    )


def test_run_creates_group_recovers_pending_before_new_entries_and_updates_state() -> None:
    async def scenario() -> None:
        stop_event = asyncio.Event()
        observed: list[str] = []

        class OneCycleRedis(FakeRedis):
            async def xreadgroup(self, *args, **kwargs):
                assert observed == [" 외"]
                result = await super().xreadgroup(*args, **kwargs)
                stop_event.set()
                return result

        fields = _fixture("caption-delta.valid.json")
        fake = OneCycleRedis(
            pending_entries=[{"message_id": "1-0"}],
            stream_entries={"1-0": ("1-0", fields)},
        )
        state = CaptionConsumerState()
        consumer = RedisCaptionConsumer(
            "redis://unused",
            "ai-api-test",
            lambda entry: observed.append(parse_caption_entry(entry).delta),
            state=state,
            block_ms=100,
            client_factory=lambda: fake,
        )

        await consumer.run(stop_event)

        assert fake.group_calls == [("ai:captions:live", "ai-rag-live", "0-0", True)]
        assert fake.pending_range_calls == ["ai-api-test", "ai-api-test"]
        assert fake.read_calls == [{"ai:captions:live": ">"}]
        assert fake.acked == ["1-0"]
        assert state.lag == 3
        assert state.pending == 2
        assert fake.closed is True

    asyncio.run(scenario())


def test_busy_group_is_the_only_ignored_group_error() -> None:
    class BusyRedis(FakeRedis):
        async def xgroup_create(self, *args, **kwargs):
            raise ResponseError("BUSYGROUP Consumer Group name already exists")

    class BrokenRedis(FakeRedis):
        async def xgroup_create(self, *args, **kwargs):
            raise ResponseError("NOPERM denied")

    asyncio.run(_consumer(BusyRedis(), lambda fields: None)._ensure_group(BusyRedis()))
    with pytest.raises(ResponseError, match="NOPERM"):
        broken = BrokenRedis()
        asyncio.run(_consumer(broken, lambda fields: None)._ensure_group(broken))


def test_trimmed_owned_pending_entry_is_dropped_and_acked() -> None:
    fake = FakeRedis(pending_entries=[{"message_id": "1-0"}])
    state = CaptionConsumerState()
    consumer = _consumer(fake, lambda entry: None, state)

    asyncio.run(consumer._drain_owned_pending(fake))

    assert fake.acked == ["1-0"]
    assert state.consumed_total == 1
    assert state.invalid_total == 1
    assert state.acked_total == 1


def test_entry_is_acked_only_after_handler_applies_it() -> None:
    fields = _fixture("caption-delta.valid.json")
    observed: list[str] = []
    fake = FakeRedis()
    state = CaptionConsumerState()
    consumer = _consumer(
        fake,
        lambda entry: observed.append(parse_caption_entry(entry).delta),
        state,
    )

    asyncio.run(consumer._process_messages(fake, [["ai:captions:live", [[b"1-0", fields]]]]))

    assert observed == [" 외"]
    assert fake.acked == ["1-0"]
    assert state.consumed_total == 1
    assert state.acked_total == 1


@pytest.mark.parametrize(
    "raw_fields",
    [
        {"type": "bad"},
        {b"delta": b"\xff"},
        {
            **_fixture("caption-delta.valid.json"),
            b"type": b"caption.delta",
        },
    ],
    ids=["invalid-contract", "invalid-utf8", "duplicate-decoded-key"],
)
def test_permanent_poison_entry_is_dropped_and_acked(
    raw_fields: dict[object, object],
) -> None:
    fake = FakeRedis()
    state = CaptionConsumerState()
    consumer = _consumer(fake, parse_caption_entry, state)

    asyncio.run(
        consumer._process_messages(
            fake,
            [["ai:captions:live", [[b"1-0", raw_fields]]]],
        )
    )

    assert fake.acked == ["1-0"]
    assert state.invalid_total == 1


def test_xack_zero_is_reported_as_a_miss_not_success() -> None:
    fake = FakeRedis(ack_results=[0])
    state = CaptionConsumerState()
    consumer = _consumer(fake, lambda entry: None, state)

    asyncio.run(
        consumer._process_messages(
            fake, [["ai:captions:live", [["1-0", _fixture("caption-delta.valid.json")]]]]
        )
    )

    assert state.acked_total == 0
    assert state.ack_miss_total == 1
    assert state.last_success_at is None


def test_xack_error_replays_pending_entry_without_duplicating_context() -> None:
    fake = FakeRedis(ack_results=[ResponseError("connection lost"), 1])
    state = CaptionConsumerState()
    store = CaptionContextStore()
    consumer = _consumer(
        fake,
        lambda fields: store.ingest(parse_caption_entry(fields)),
        state,
    )
    messages = [["ai:captions:live", [["1-0", _fixture("caption-delta.valid.json")]]]]

    with pytest.raises(ResponseError, match="connection lost"):
        asyncio.run(consumer._process_messages(fake, messages))
    asyncio.run(consumer._process_messages(fake, messages))

    assert store.query("session-1", 41_000).text == " 외"
    assert store.metrics_snapshot()["duplicate_event_total"] == 1
    assert state.consumed_total == 2
    assert state.acked_total == 1


def test_transient_processing_failure_stays_pending() -> None:
    fake = FakeRedis()
    state = CaptionConsumerState()
    consumer = _consumer(
        fake, lambda entry: (_ for _ in ()).throw(RuntimeError("temporary")), state
    )

    with pytest.raises(RuntimeError, match="temporary"):
        asyncio.run(
            consumer._process_messages(
                fake, [["ai:captions:live", [["1-0", _fixture("caption-delta.valid.json")]]]]
            )
        )

    assert fake.acked == []
    assert state.processing_error_total == 1


def test_factory_failure_reconnects_instead_of_ending_consumer_task() -> None:
    async def scenario() -> None:
        stop_event = asyncio.Event()

        class StopRedis(FakeRedis):
            async def xreadgroup(self, *args, **kwargs):
                stop_event.set()
                return []

        healthy = StopRedis()
        factory_calls = 0

        def factory():
            nonlocal factory_calls
            factory_calls += 1
            if factory_calls == 1:
                raise ValueError("invalid client setup")
            return healthy

        state = CaptionConsumerState()
        consumer = RedisCaptionConsumer(
            "redis://unused",
            "ai-api-test",
            lambda fields: None,
            state=state,
            block_ms=100,
            reconnect_min_seconds=0.001,
            reconnect_max_seconds=0.001,
            client_factory=factory,
        )

        await consumer.run(stop_event)

        assert factory_calls == 2
        assert state.reconnect_total == 1
        assert healthy.closed is True

    asyncio.run(scenario())


def test_client_close_failure_is_degraded_without_escaping_run_loop() -> None:
    async def scenario() -> None:
        stop_event = asyncio.Event()

        class CloseFailureRedis(FakeRedis):
            async def xreadgroup(self, *args, **kwargs):
                stop_event.set()
                return []

            async def aclose(self):
                raise OSError("close failed")

        fake = CloseFailureRedis()
        state = CaptionConsumerState()
        consumer = RedisCaptionConsumer(
            "redis://unused",
            "ai-api-test",
            lambda fields: None,
            state=state,
            block_ms=100,
            client_factory=lambda: fake,
        )

        await consumer.run(stop_event)

        assert state.degraded is True
        assert state.last_error_code == "OSError"

    asyncio.run(scenario())


@pytest.mark.skipif(
    not os.getenv("AI_API_TEST_REDIS_URL"),
    reason="set AI_API_TEST_REDIS_URL to an isolated Redis database",
)
def test_real_consumer_recovers_its_owned_pending_entry_after_restart() -> None:
    async def scenario() -> None:
        client = Redis.from_url(os.environ["AI_API_TEST_REDIS_URL"], decode_responses=True)
        stream = f"e5:test:restart:{uuid4()}"
        consumer_name = "rag-e5-restart"
        store = CaptionContextStore()
        state = CaptionConsumerState()
        stop_event = asyncio.Event()
        task: asyncio.Task | None = None
        try:
            await client.xgroup_create(
                stream,
                CAPTION_CONSUMER_GROUP,
                "0-0",
                mkstream=True,
            )
            entry_id = await client.xadd(stream, _fixture("caption-delta.valid.json"))
            delivered = await client.xreadgroup(
                CAPTION_CONSUMER_GROUP,
                consumer_name,
                {stream: ">"},
                count=1,
                block=1_000,
            )
            assert delivered[0][1][0][0] == entry_id
            assert (await client.xpending(stream, CAPTION_CONSUMER_GROUP))["pending"] == 1

            consumer = RedisCaptionConsumer(
                os.environ["AI_API_TEST_REDIS_URL"],
                consumer_name,
                lambda fields: store.ingest(parse_caption_entry(fields)),
                state=state,
                stream_key=stream,
                block_ms=100,
            )
            task = asyncio.create_task(consumer.run(stop_event))
            await _wait_until(
                lambda: store.query("session-1", 41_000).available,
                task=task,
            )
            await _wait_until(lambda: state.acked_total == 1, task=task)

            assert store.query("session-1", 41_000).text == " 외"
            assert (await client.xpending(stream, CAPTION_CONSUMER_GROUP))["pending"] == 0
        finally:
            stop_event.set()
            try:
                if task is not None:
                    await asyncio.wait_for(task, timeout=2)
            finally:
                try:
                    await client.delete(stream)
                finally:
                    await client.aclose()

    asyncio.run(scenario())


@pytest.mark.skipif(
    not os.getenv("AI_API_TEST_REDIS_URL"),
    reason="set AI_API_TEST_REDIS_URL to an isolated Redis database",
)
def test_real_consumer_builds_context_and_keeps_spring_group_independent() -> None:
    async def scenario() -> None:
        client = Redis.from_url(os.environ["AI_API_TEST_REDIS_URL"], decode_responses=True)
        stream = f"e5:test:consumer:{uuid4()}"
        store = CaptionContextStore()
        state = CaptionConsumerState()
        consumer = RedisCaptionConsumer(
            os.environ["AI_API_TEST_REDIS_URL"],
            "rag-e5-test",
            lambda fields: store.ingest(parse_caption_entry(fields)),
            state=state,
            stream_key=stream,
            block_ms=100,
        )
        stop_event = asyncio.Event()
        task = asyncio.create_task(consumer.run(stop_event))
        try:
            await _wait_until(lambda: state.connected, task=task)
            await client.xgroup_create(stream, "spring-live", "0-0", mkstream=True)
            entry_id = await client.xadd(stream, _fixture("caption-delta.valid.json"))
            await _wait_until(
                lambda: store.query("session-1", 41_000).available,
                task=task,
            )
            await _wait_until(lambda: state.acked_total == 1, task=task)

            spring_messages = await client.xreadgroup(
                "spring-live", "spring-e5-test", {stream: ">"}, count=1, block=1_000
            )
            spring_entry_id = spring_messages[0][1][0][0]
            assert spring_entry_id == entry_id
            assert store.query("session-1", 41_000).text == " 외"
            assert state.acked_total == 1
            assert (await client.xpending(stream, "spring-live"))["pending"] == 1
            assert (await client.xpending(stream, "ai-rag-live"))["pending"] == 0
            assert await client.xack(stream, "spring-live", spring_entry_id) == 1
            assert (await client.xpending(stream, "spring-live"))["pending"] == 0
        finally:
            stop_event.set()
            try:
                await asyncio.wait_for(task, timeout=2)
            finally:
                try:
                    await client.delete(stream)
                finally:
                    await client.aclose()

    asyncio.run(scenario())


async def _wait_until(
    predicate: Callable[[], bool],
    *,
    task: asyncio.Task[None] | None = None,
    timeout_seconds: float = 2.0,
) -> None:
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    while not predicate():
        if task is not None and task.done():
            if task.cancelled():
                raise AssertionError("consumer task was cancelled before the condition")
            exception = task.exception()
            if exception is not None:
                raise AssertionError("consumer task failed before the condition") from exception
            raise AssertionError("consumer task stopped before the condition")
        if asyncio.get_running_loop().time() >= deadline:
            raise AssertionError("condition was not reached before timeout")
        await asyncio.sleep(0.01)
