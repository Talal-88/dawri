"""Liveness and readiness endpoints."""

from fastapi import APIRouter, Depends, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redis import get_redis
from app.db.session import get_session
from app.schemas.health import HealthResponse, ReadinessResponse
from app.services import health as health_service

router = APIRouter(prefix="/health", tags=["system"])


@router.get("", response_model=HealthResponse, summary="Liveness check")
async def health() -> HealthResponse:
    return HealthResponse(status="ok", version=get_settings().app_version)


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness check (PostgreSQL and Redis)",
    responses={503: {"model": ReadinessResponse, "description": "A dependency is down"}},
)
async def ready(
    response: Response,
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> ReadinessResponse:
    result = await health_service.readiness(session, redis)
    if result.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
