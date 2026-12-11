"""Database constraints that protect queue rules even if application code has a bug."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Counter, StaffSession, TicketStatus
from tests.factories import make_branch, make_counter, make_service, make_ticket, make_user

pytestmark = pytest.mark.integration


async def test_ticket_number_is_unique_per_service_and_day(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    await make_ticket(db_session, service, 1)

    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await make_ticket(db_session, service, 1)


async def test_same_number_is_allowed_on_another_day(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    await make_ticket(db_session, service, 1)

    ticket = await make_ticket(db_session, service, 1, service_day=date(2026, 12, 12))

    assert ticket.id is not None


async def test_device_can_hold_only_one_active_ticket_per_branch(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    await make_ticket(db_session, service, 1, device_token_hash="a" * 64)

    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await make_ticket(db_session, service, 2, device_token_hash="a" * 64)


async def test_device_can_join_again_after_its_ticket_is_finished(
    db_session: AsyncSession,
) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    await make_ticket(
        db_session, service, 1, device_token_hash="b" * 64, status=TicketStatus.SERVED
    )

    ticket = await make_ticket(db_session, service, 2, device_token_hash="b" * 64)

    assert ticket.status == TicketStatus.WAITING


async def test_service_prefix_must_be_upper_case_letters(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)

    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await make_service(db_session, branch, prefix="a1")


async def test_branch_slug_must_be_url_safe(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await make_branch(db_session, slug="Not Valid")


async def test_counter_can_have_only_one_open_staff_session(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    counter = await make_counter(db_session, branch, [service])
    first = await make_user(db_session)
    second = await make_user(db_session)
    db_session.add(StaffSession(user_id=first.id, counter_id=counter.id))
    await db_session.flush()

    savepoint = await db_session.begin_nested()
    db_session.add(StaffSession(user_id=second.id, counter_id=counter.id))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await savepoint.rollback()


async def test_counter_services_relationship(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    general = await make_service(db_session, branch, prefix="A")
    accounts = await make_service(db_session, branch, prefix="B")
    counter = await make_counter(db_session, branch, [general, accounts])
    counter_id = counter.id
    db_session.expunge_all()

    loaded = await db_session.scalar(
        select(Counter).where(Counter.id == counter_id).options(selectinload(Counter.services))
    )

    assert loaded is not None
    assert sorted(s.prefix for s in loaded.services) == ["A", "B"]
