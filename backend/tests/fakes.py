"""In-memory stand-ins for external services used in tests."""

import time

from redis.exceptions import ConnectionError as RedisConnectionError


class FakeRedis:
    """The few Redis commands the app uses, kept in a dict. Expiry uses a fake clock."""

    def __init__(self, *, broken: bool = False) -> None:
        self.values: dict[str, int] = {}
        self.expires_at: dict[str, float] = {}
        self.broken = broken
        self.now = time.monotonic()

    def _check(self) -> None:
        if self.broken:
            raise RedisConnectionError("redis is down")
        for key, deadline in list(self.expires_at.items()):
            if self.now >= deadline:
                self.values.pop(key, None)
                self.expires_at.pop(key, None)

    def advance(self, seconds: float) -> None:
        self.now += seconds

    async def ping(self) -> bool:
        self._check()
        return True

    async def incr(self, key: str) -> int:
        self._check()
        self.values[key] = self.values.get(key, 0) + 1
        return self.values[key]

    async def expire(self, key: str, seconds: int) -> bool:
        self._check()
        self.expires_at[key] = self.now + seconds
        return True

    async def ttl(self, key: str) -> int:
        self._check()
        if key not in self.expires_at:
            return -1
        return max(int(self.expires_at[key] - self.now), 0)
