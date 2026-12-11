"""The demo seed creates a usable branch and is safe to run twice."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import verify_password
from app.db.models import Branch, Counter, Service, User, UserRole
from app.services.seed import DEMO_BRANCH_SLUG, seed_demo

pytestmark = pytest.mark.integration

ADMIN_PASSWORD = "Admin-Pass-123"
STAFF_PASSWORD = "Staff-Pass-123"


async def run_seed(session: AsyncSession) -> list[str]:
    report = await seed_demo(session, admin_password=ADMIN_PASSWORD, staff_password=STAFF_PASSWORD)
    return report.created


async def count(session: AsyncSession, model: type) -> int:
    return await session.scalar(select(func.count()).select_from(model)) or 0


async def test_seed_creates_the_demo_branch(db_session: AsyncSession) -> None:
    created = await run_seed(db_session)

    assert "branch demo" in created
    branch = await db_session.scalar(select(Branch).where(Branch.slug == DEMO_BRANCH_SLUG))
    assert branch is not None
    services = (
        await db_session.scalars(select(Service).where(Service.branch_id == branch.id))
    ).all()
    assert sorted(s.prefix for s in services) == ["A", "B", "C"]
    assert all(s.name_ar for s in services)


async def test_counters_are_linked_to_their_services(db_session: AsyncSession) -> None:
    await run_seed(db_session)

    counter = await db_session.scalar(
        select(Counter).where(Counter.name == "Counter 2").options(selectinload(Counter.services))
    )

    assert counter is not None
    assert sorted(s.prefix for s in counter.services) == ["A", "B", "C"]


async def test_seed_accounts_can_log_in(db_session: AsyncSession) -> None:
    await run_seed(db_session)

    admin = await db_session.scalar(select(User).where(User.email == "admin@dawri.test"))
    staff = await db_session.scalar(select(User).where(User.email == "staff1@dawri.test"))

    assert admin is not None
    assert admin.role == UserRole.ADMIN
    assert staff is not None
    assert staff.role == UserRole.STAFF
    assert verify_password(admin.password_hash, ADMIN_PASSWORD)
    assert verify_password(staff.password_hash, STAFF_PASSWORD)


async def test_running_the_seed_twice_creates_nothing_new(db_session: AsyncSession) -> None:
    await run_seed(db_session)
    before = [await count(db_session, m) for m in (Branch, Service, Counter, User)]

    created_again = await run_seed(db_session)

    after = [await count(db_session, m) for m in (Branch, Service, Counter, User)]
    assert created_again == []
    assert before == after
