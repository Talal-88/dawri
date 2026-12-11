"""The migration chain must apply and roll back cleanly."""

import asyncio

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.engine import Connection

from app.db.base import Base
from app.db.session import engine
from tests.conftest import alembic_config

pytestmark = pytest.mark.integration


async def test_downgrade_to_base_and_upgrade_again(migrated_db: None) -> None:
    config = alembic_config()

    await asyncio.to_thread(command.downgrade, config, "base")
    await asyncio.to_thread(command.upgrade, config, "head")


async def test_models_match_the_migrations(migrated_db: None) -> None:
    def diff(connection: Connection) -> list[object]:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        return list(compare_metadata(context, Base.metadata))

    async with engine.connect() as connection:
        differences = await connection.run_sync(diff)

    assert differences == []
