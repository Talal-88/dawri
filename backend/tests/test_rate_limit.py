"""Rate limiting of the join endpoint."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import get_settings
from app.core.redis import get_redis
from app.main import app
from tests.factories import make_branch, make_service
from tests.fakes import FakeRedis


async def test_requests_within_the_limit_are_allowed() -> None:
    redis = FakeRedis()

    results = [await rate_limit.hit(redis, "k", 3, 60) for _ in range(3)]  # type: ignore[arg-type]

    assert all(r.allowed for r in results)
    assert [r.remaining for r in results] == [2, 1, 0]


async def test_request_over_the_limit_is_refused_with_retry_after() -> None:
    redis = FakeRedis()
    for _ in range(3):
        await rate_limit.hit(redis, "k", 3, 60)  # type: ignore[arg-type]
    redis.advance(20)

    result = await rate_limit.hit(redis, "k", 3, 60)  # type: ignore[arg-type]

    assert not result.allowed
    assert result.retry_after == 40


async def test_window_resets_after_it_expires() -> None:
    redis = FakeRedis()
    for _ in range(4):
        await rate_limit.hit(redis, "k", 3, 60)  # type: ignore[arg-type]
    redis.advance(61)

    assert (await rate_limit.hit(redis, "k", 3, 60)).allowed  # type: ignore[arg-type]


async def test_fails_open_when_redis_is_down() -> None:
    result = await rate_limit.hit(FakeRedis(broken=True), "k", 3, 60)  # type: ignore[arg-type]

    assert result.allowed


@pytest.mark.integration
async def test_join_endpoint_returns_429_after_the_limit(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    redis = FakeRedis()
    app.dependency_overrides[get_redis] = lambda: redis
    limit = get_settings().join_rate_limit

    statuses = [
        (
            await api_client.post(
                f"/api/v1/branches/{branch.slug}/tickets", json={"service_id": service.id}
            )
        ).status_code
        for _ in range(limit + 1)
    ]

    assert statuses[:limit] == [201] * limit
    assert statuses[-1] == 429
    last = await api_client.post(
        f"/api/v1/branches/{branch.slug}/tickets", json={"service_id": service.id}
    )
    assert last.json()["error"]["code"] == "rate_limited"
    assert int(last.headers["Retry-After"]) > 0
