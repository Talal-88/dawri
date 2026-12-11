"""Dependency checks used by the readiness endpoint."""

import asyncio

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.schemas.health import CheckStatus, ReadinessResponse

logger = get_logger(__name__)

CHECK_TIMEOUT_SECONDS = 2.0


async def check_database(session: AsyncSession) -> CheckStatus:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - any failure means "not ready"
        logger.warning("database_check_failed", error=str(exc))
        return "error"
    return "ok"


async def check_redis(redis: Redis) -> CheckStatus:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await redis.ping()
    except Exception as exc:  # noqa: BLE001 - any failure means "not ready"
        logger.warning("redis_check_failed", error=str(exc))
        return "error"
    return "ok"


async def readiness(session: AsyncSession, redis: Redis) -> ReadinessResponse:
    checks: dict[str, CheckStatus] = {
        "database": await check_database(session),
        "redis": await check_redis(redis),
    }
    overall: CheckStatus = "ok" if all(v == "ok" for v in checks.values()) else "error"
    return ReadinessResponse(status=overall, checks=checks)
