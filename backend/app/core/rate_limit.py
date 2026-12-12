"""Fixed-window rate limiting stored in Redis, shared by all backend workers."""

from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after: int


async def hit(redis: Redis, key: str, limit: int, window_seconds: int) -> RateLimitResult:
    """Count one request for `key` and say whether it is within `limit` per window.

    If Redis is down the request is allowed (fail open): a broken rate limiter must not stop
    customers from taking tickets.
    """
    try:
        count = int(await redis.incr(key))
        if count == 1:
            await redis.expire(key, window_seconds)
        if count <= limit:
            return RateLimitResult(allowed=True, remaining=limit - count, retry_after=0)
        ttl = int(await redis.ttl(key))
        return RateLimitResult(allowed=False, remaining=0, retry_after=max(ttl, 1))
    except RedisError as exc:
        logger.warning("rate_limit_unavailable", key=key, error=str(exc))
        return RateLimitResult(allowed=True, remaining=limit, retry_after=0)
