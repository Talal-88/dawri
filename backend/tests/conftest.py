"""Shared test fixtures.

Unit tests need nothing. Tests that use the ``db_session`` or ``api_client`` fixtures need
PostgreSQL: they run against a separate ``dawri_test`` database that is recreated and migrated
once per test run. Each test runs inside a transaction that is rolled back at the end, so tests
never see each other's data.

When PostgreSQL is not reachable these tests are skipped, unless ``REQUIRE_DB=1`` is set (as in
CI), in which case they fail.
"""

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

os.environ.setdefault("POSTGRES_DB", "dawri_test")
os.environ.setdefault("APP_ENV", "test")

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redis import get_redis
from app.db.session import engine, get_session
from app.main import app
from app.realtime import broker
from app.realtime.broker import RecordingBroker
from tests.fakes import FakeRedis

BACKEND_DIR = Path(__file__).resolve().parent.parent


def alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", get_settings().database_url)
    config.attributes["configure_logger"] = False
    return config


async def _recreate_test_database() -> None:
    settings = get_settings()
    if not settings.postgres_db.endswith("_test"):
        raise RuntimeError("Refusing to recreate a database whose name does not end in _test")
    conn = await asyncpg.connect(
        user=settings.postgres_user,
        password=settings.postgres_password,
        host=settings.postgres_host,
        port=settings.postgres_port,
        database="postgres",
        timeout=3,
    )
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{settings.postgres_db}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{settings.postgres_db}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
async def migrated_db() -> AsyncIterator[None]:
    try:
        await _recreate_test_database()
    except (OSError, asyncpg.PostgresError, TimeoutError) as exc:
        if os.environ.get("REQUIRE_DB") == "1":
            raise
        pytest.skip(f"PostgreSQL is not available: {exc}")
    await asyncio.to_thread(command.upgrade, alembic_config(), "head")
    yield
    await engine.dispose()


@pytest.fixture
async def db_session(migrated_db: None) -> AsyncIterator[AsyncSession]:
    """A session whose work is rolled back after the test, even if the code commits."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest.fixture(autouse=True)
def recorded_events() -> Iterator[RecordingBroker]:
    """Every test publishes into a list instead of Redis. Tests can read the events."""
    recording = RecordingBroker()
    previous = broker.set_broker(recording)
    yield recording
    broker.set_broker(previous)


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()


@pytest.fixture
async def api_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """HTTP client whose requests use the test transaction and an in-memory Redis."""

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    fake_redis = FakeRedis()
    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_redis] = lambda: fake_redis
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()
