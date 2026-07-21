from __future__ import annotations

import asyncio

from redis.asyncio import Redis

from app.jobs.lifecycle import LifecycleFailure

_RENEW_IF_OWNER = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('EXPIRE', KEYS[1], ARGV[2])
end
return 0
"""

_DELETE_IF_OWNER = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""


class SessionLeaseLostError(LifecycleFailure):
    error_code = "SESSION_LEASE_LOST"
    public_message = "session lease ownership was lost"
    retryable = True


class RedisSessionLease:
    def __init__(
        self,
        client: Redis,
        session_id: str,
        owner_id: str,
        *,
        ttl_seconds: int = 30,
    ) -> None:
        if ttl_seconds < 3:
            raise ValueError("lease ttl must be at least 3 seconds")
        self._client = client
        self._key = f"agent:session:{session_id}"
        self._owner_id = owner_id
        self._ttl_seconds = ttl_seconds
        self._renew_interval = ttl_seconds / 3
        self._renew_task: asyncio.Task[None] | None = None
        self._lost = asyncio.Event()
        self._failure: BaseException | None = None

    async def acquire(self) -> bool:
        acquired = await self._client.set(
            self._key,
            self._owner_id,
            nx=True,
            ex=self._ttl_seconds,
        )
        if not acquired:
            return False
        self._renew_task = asyncio.create_task(self._renew_until_released())
        return True

    async def wait_lost(self) -> None:
        await self._lost.wait()
        if self._failure is not None:
            raise SessionLeaseLostError(f"session lease lost: {self._key}") from self._failure
        raise SessionLeaseLostError(f"session lease ownership changed: {self._key}")

    async def release(self) -> None:
        task = self._renew_task
        self._renew_task = None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await self._client.eval(_DELETE_IF_OWNER, 1, self._key, self._owner_id)

    async def _renew_until_released(self) -> None:
        try:
            while True:
                await asyncio.sleep(self._renew_interval)
                renewed = await self._client.eval(
                    _RENEW_IF_OWNER,
                    1,
                    self._key,
                    self._owner_id,
                    self._ttl_seconds,
                )
                if not renewed:
                    self._lost.set()
                    return
        except asyncio.CancelledError:
            raise
        except BaseException as exc:
            self._failure = exc
            self._lost.set()
