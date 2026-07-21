import asyncio

import pytest

from app.adapters.redis_session_lease import RedisSessionLease, SessionLeaseLostError


class FakeRedis:
    def __init__(self, *, acquired: bool = True, renewed: int = 1) -> None:
        self.acquired = acquired
        self.renewed = renewed
        self.set_calls: list[tuple[object, ...]] = []
        self.eval_calls: list[tuple[object, ...]] = []

    async def set(self, *args: object, **kwargs: object) -> bool:
        self.set_calls.append((*args, kwargs))
        return self.acquired

    async def eval(self, *args: object) -> int:
        self.eval_calls.append(args)
        if "EXPIRE" in str(args[0]):
            return self.renewed
        return 1


async def test_acquires_and_releases_only_the_owned_session_key() -> None:
    redis = FakeRedis()
    lease = RedisSessionLease(redis, "session-1", "job-1")  # type: ignore[arg-type]

    assert await lease.acquire() is True
    await lease.release()

    assert redis.set_calls == [
        ("agent:session:session-1", "job-1", {"nx": True, "ex": 30})
    ]
    assert "DEL" in str(redis.eval_calls[-1][0])
    assert redis.eval_calls[-1][2:] == ("agent:session:session-1", "job-1")


async def test_rejects_session_key_already_owned_by_another_job() -> None:
    redis = FakeRedis(acquired=False)
    lease = RedisSessionLease(redis, "session-1", "job-2")  # type: ignore[arg-type]

    assert await lease.acquire() is False


async def test_renewal_ownership_loss_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    redis = FakeRedis(renewed=0)
    lease = RedisSessionLease(redis, "session-1", "job-1", ttl_seconds=3)  # type: ignore[arg-type]
    original_sleep = asyncio.sleep

    async def no_delay(_seconds: float) -> None:
        await original_sleep(0)

    monkeypatch.setattr("app.adapters.redis_session_lease.asyncio.sleep", no_delay)
    assert await lease.acquire() is True

    with pytest.raises(SessionLeaseLostError, match="ownership changed"):
        await lease.wait_lost()

    await lease.release()
