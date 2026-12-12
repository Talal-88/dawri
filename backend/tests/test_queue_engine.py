"""Queue engine rules: numbering, joining, position and calling the next customer."""

from datetime import UTC, datetime, time, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.db.models import Branch, BranchStatus, Service, StaffSession, TicketStatus, User
from app.repositories import branches as branches_repo
from app.services import queue
from app.services.eta import estimate_wait_minutes
from tests.factories import make_branch, make_counter, make_service, make_user

NOW = datetime(2026, 12, 12, 7, 0, tzinfo=UTC)  # 11:00 in Muscat


# ---- Pure functions (no database) ----


def test_ticket_code_is_zero_padded() -> None:
    assert queue.ticket_code("A", 7) == "A-007"
    assert queue.ticket_code("BC", 1234) == "BC-1234"


def test_service_day_uses_the_branch_time_zone() -> None:
    branch = Branch(timezone="Asia/Muscat")
    late_evening_utc = datetime(2026, 12, 11, 21, 30, tzinfo=UTC)  # 01:30 next day in Muscat

    assert queue.service_day(branch, late_evening_utc).isoformat() == "2026-12-12"


@pytest.mark.parametrize(
    ("people_ahead", "minutes", "counters", "expected"),
    [(0, 5, 1, 0), (3, 5, 1, 15), (3, 5, 2, 8), (1, 4.5, 0, 5)],
)
def test_estimate_wait(people_ahead: int, minutes: float, counters: int, expected: int) -> None:
    assert estimate_wait_minutes(people_ahead, minutes, counters) == expected


def test_service_hours() -> None:
    branch = Branch(timezone="Asia/Muscat", status=BranchStatus.OPEN)
    service = Service(is_active=True, opens_at=time(8, 0), closes_at=time(14, 0))

    assert queue.is_service_open(branch, service, NOW)
    assert not queue.is_service_open(branch, service, NOW.replace(hour=11))  # 15:00 local
    assert not queue.is_service_open(branch, service, NOW.replace(hour=3))  # 07:00 local


# ---- Database tests ----


async def setup_branch(db: AsyncSession) -> tuple[Branch, Service, Service]:
    branch = await make_branch(db)
    general = await make_service(db, branch, prefix="A", default_service_min=5.0)
    accounts = await make_service(db, branch, prefix="B", default_service_min=10.0)
    return branch, general, accounts


async def start_session(
    db: AsyncSession, branch: Branch, services: list[Service]
) -> tuple[User, StaffSession]:
    counter = await make_counter(db, branch, services)
    user = await make_user(db, branch_id=branch.id)
    db.add(StaffSession(user_id=user.id, counter_id=counter.id))
    await db.flush()
    staff_session = await branches_repo.get_open_staff_session(db, user.id)
    assert staff_session is not None
    return user, staff_session


@pytest.mark.integration
async def test_numbers_increase_per_service_and_restart_each_day(db_session: AsyncSession) -> None:
    branch, general, accounts = await setup_branch(db_session)

    a1 = await queue.join(db_session, branch.slug, general.id, None, NOW)
    a2 = await queue.join(db_session, branch.slug, general.id, None, NOW)
    b1 = await queue.join(db_session, branch.slug, accounts.id, None, NOW)
    tomorrow = await queue.join(db_session, branch.slug, general.id, None, NOW + timedelta(days=1))

    assert [a1.ticket.code, a2.ticket.code, b1.ticket.code] == ["A-001", "A-002", "B-001"]
    assert tomorrow.ticket.code == "A-001"


@pytest.mark.integration
async def test_join_returns_a_token_that_matches_the_ticket(db_session: AsyncSession) -> None:
    from app.core.security import ticket_token_matches

    branch, general, _ = await setup_branch(db_session)

    result = await queue.join(db_session, branch.slug, general.id, None, NOW)

    assert len(result.token) >= 40
    assert ticket_token_matches(result.token, result.ticket.device_token_hash)


@pytest.mark.integration
async def test_join_refuses_unknown_branch_and_service(db_session: AsyncSession) -> None:
    branch, _, _ = await setup_branch(db_session)

    with pytest.raises(NotFoundError):
        await queue.join(db_session, "no-such-branch", 1, None, NOW)
    with pytest.raises(NotFoundError):
        await queue.join(db_session, branch.slug, 999_999, None, NOW)


@pytest.mark.integration
@pytest.mark.parametrize("status", [BranchStatus.PAUSED, BranchStatus.CLOSED])
async def test_join_refused_when_branch_is_not_open(
    db_session: AsyncSession, status: BranchStatus
) -> None:
    branch = await make_branch(db_session, status=status)
    service = await make_service(db_session, branch)

    with pytest.raises(AppError, match="not taking new tickets"):
        await queue.join(db_session, branch.slug, service.id, None, NOW)


@pytest.mark.integration
async def test_join_refused_outside_service_hours(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch, opens_at=time(8), closes_at=time(10))

    with pytest.raises(AppError, match="closed"):
        await queue.join(db_session, branch.slug, service.id, None, NOW)


@pytest.mark.integration
async def test_one_active_ticket_per_device(db_session: AsyncSession) -> None:
    branch, general, accounts = await setup_branch(db_session)
    first = await queue.join(db_session, branch.slug, general.id, None, NOW)

    with pytest.raises(ConflictError) as error:
        await queue.join(db_session, branch.slug, accounts.id, first.token, NOW)

    assert error.value.code == "active_ticket_exists"
    assert error.value.details == {"ticket_id": first.ticket.id}


@pytest.mark.integration
async def test_device_keeps_its_token_after_its_ticket_ends(db_session: AsyncSession) -> None:
    branch, general, _ = await setup_branch(db_session)
    first = await queue.join(db_session, branch.slug, general.id, None, NOW)
    first.ticket.status = TicketStatus.SERVED
    await db_session.flush()

    second = await queue.join(db_session, branch.slug, general.id, first.token, NOW)

    assert second.token == first.token
    assert second.ticket.code == "A-002"


@pytest.mark.integration
async def test_position_and_estimated_wait(db_session: AsyncSession) -> None:
    branch, general, _ = await setup_branch(db_session)
    tickets = [
        (
            await queue.join(db_session, branch.slug, general.id, None, NOW + timedelta(seconds=i))
        ).ticket
        for i in range(3)
    ]

    view = await queue.ticket_view(db_session, tickets[2])

    assert view.position == 3
    assert view.people_ahead == 2
    assert view.estimated_wait_min == 10  # 2 people x 5 minutes, no open counter counts as 1
    assert view.now_serving is None


@pytest.mark.integration
async def test_call_next_takes_the_oldest_ticket_across_the_counter_services(
    db_session: AsyncSession,
) -> None:
    branch, general, accounts = await setup_branch(db_session)
    b1 = await queue.join(db_session, branch.slug, accounts.id, None, NOW)
    a1 = await queue.join(db_session, branch.slug, general.id, None, NOW + timedelta(seconds=1))
    user, staff_session = await start_session(db_session, branch, [general, accounts])

    first = await queue.call_next(db_session, user, staff_session, NOW)
    assert first is not None
    first.status = TicketStatus.SERVING
    second = await queue.call_next(db_session, user, staff_session, NOW)

    assert first.id == b1.ticket.id
    assert second is not None
    assert second.id == a1.ticket.id
    assert first.status == TicketStatus.SERVED  # completed automatically by the next call
    assert second.counter_id == staff_session.counter_id
    assert second.called_by == user.id


@pytest.mark.integration
async def test_call_next_only_uses_the_counter_services(db_session: AsyncSession) -> None:
    branch, general, accounts = await setup_branch(db_session)
    await queue.join(db_session, branch.slug, accounts.id, None, NOW)
    user, staff_session = await start_session(db_session, branch, [general])

    assert await queue.call_next(db_session, user, staff_session, NOW) is None


@pytest.mark.integration
async def test_call_next_refuses_while_a_ticket_is_called_but_not_served(
    db_session: AsyncSession,
) -> None:
    branch, general, _ = await setup_branch(db_session)
    for i in range(2):
        await queue.join(db_session, branch.slug, general.id, None, NOW + timedelta(seconds=i))
    user, staff_session = await start_session(db_session, branch, [general])
    await queue.call_next(db_session, user, staff_session, NOW)

    with pytest.raises(ConflictError) as error:
        await queue.call_next(db_session, user, staff_session, NOW)

    assert error.value.code == "ticket_still_called"


@pytest.mark.integration
async def test_call_next_updates_now_serving(db_session: AsyncSession) -> None:
    branch, general, _ = await setup_branch(db_session)
    first = await queue.join(db_session, branch.slug, general.id, None, NOW)
    second = await queue.join(db_session, branch.slug, general.id, None, NOW + timedelta(seconds=1))
    user, staff_session = await start_session(db_session, branch, [general])

    await queue.call_next(db_session, user, staff_session, NOW)
    view = await queue.ticket_view(db_session, second.ticket)

    assert view.now_serving == first.ticket.code
    assert view.position == 1
