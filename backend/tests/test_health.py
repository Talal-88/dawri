"""Tests for the liveness and readiness endpoints."""

from typing import Any

from httpx import AsyncClient

from app import __version__
from app.core.redis import get_redis
from app.db.session import get_session
from app.main import app


class FakeSession:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    async def execute(self, *_: Any) -> None:
        if self.fail:
            raise ConnectionError("database down")


class FakeRedis:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    async def ping(self) -> bool:
        if self.fail:
            raise ConnectionError("redis down")
        return True


def override(*, db_fail: bool = False, redis_fail: bool = False) -> None:
    async def fake_session() -> Any:
        yield FakeSession(fail=db_fail)

    app.dependency_overrides[get_session] = fake_session
    app.dependency_overrides[get_redis] = lambda: FakeRedis(fail=redis_fail)


async def test_health_returns_ok_and_version(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
    assert "X-Request-ID" in response.headers


async def test_ready_when_all_dependencies_are_up(client: AsyncClient) -> None:
    override()

    response = await client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}


async def test_ready_returns_503_when_database_is_down(client: AsyncClient) -> None:
    override(db_fail=True)

    response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "error", "redis": "ok"}


async def test_ready_returns_503_when_redis_is_down(client: AsyncClient) -> None:
    override(redis_fail=True)

    response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "error"}


async def test_request_id_header_is_echoed(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "abc123"})

    assert response.headers["X-Request-ID"] == "abc123"
