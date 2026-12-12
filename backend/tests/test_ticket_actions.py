"""Ticket actions at the service layer: allowed and refused status changes."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, UnauthorizedError
from app.db.models import Branch, Service, StaffSession, Ticket, TicketStatus, User
from app.repositories import branches as branches_repo
from app.services import queue, ticket_actions
from tests.factories import make_branch, make_counter, make_service, make_user

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 12, 7, 0, tzinfo=UTC)


class Scenario:
    branch: Branch
    general: Service
    accounts: Service
    user: User
    staff_session: StaffSession


@pytest.fixture
async def s(db_session: AsyncSession) -> Scenario:
    sc = Scenario()
    sc.branch = await make_branch(db_session, no_show_hold_min=5)
    sc.general = await make_service(db_session, sc.branch, prefix="A")
    sc.accounts = await make_service(db_session, sc.branch, prefix="B")
    counter = await make_counter(db_session, sc.branch, [sc.general, sc.accounts])
    sc.user = await make_user(db_session, branch_id=sc.branch.id)
    db_session.add(StaffSession(user_id=sc.user.id, counter_id=counter.id))
    await db_session.flush()
    staff_session = await branches_repo.get_open_staff_session(db_session, sc.user.id)
    assert staff_session is not None
    sc.staff_session = staff_session
    return sc


async def join(db: AsyncSession, s: Scenario, seconds: int = 0) -> queue.JoinResult:
    return await queue.join(db, s.branch.slug, s.general.id, None, NOW + timedelta(seconds=seconds))


async def called_ticket(db: AsyncSession, s: Scenario) -> Ticket:
    await join(db, s)
    ticket = await queue.call_next(db, s.user, s.staff_session, NOW)
    assert ticket is not None
    return ticket


async def test_full_service_flow(db_session: AsyncSession, s: Scenario) -> None:
    ticket = await called_ticket(db_session, s)

    ticket = await ticket_actions.serve(db_session, s.staff_session, ticket.id, NOW)
    assert ticket.status == TicketStatus.SERVING
    assert ticket.served_at == NOW

    ticket = await ticket_actions.complete(db_session, s.staff_session, ticket.id, NOW)
    assert ticket.status == TicketStatus.SERVED
    assert ticket.finished_at == NOW


async def test_recall_counts_recalls(db_session: AsyncSession, s: Scenario) -> None:
    ticket = await called_ticket(db_session, s)

    ticket = await ticket_actions.recall(db_session, s.staff_session, ticket.id, NOW)
    ticket = await ticket_actions.recall(db_session, s.staff_session, ticket.id, NOW)

    assert ticket.status == TicketStatus.CALLED
    assert ticket.recall_count == 2


async def test_no_show_can_be_recalled_within_the_hold_time(
    db_session: AsyncSession, s: Scenario
) -> None:
    ticket = await called_ticket(db_session, s)
    await ticket_actions.no_show(db_session, s.staff_session, ticket.id, NOW)

    ticket = await ticket_actions.recall(
        db_session, s.staff_session, ticket.id, NOW + timedelta(minutes=4)
    )

    assert ticket.status == TicketStatus.CALLED
    assert ticket.finished_at is None


async def test_no_show_expires_after_the_hold_time(db_session: AsyncSession, s: Scenario) -> None:
    ticket = await called_ticket(db_session, s)
    await ticket_actions.no_show(db_session, s.staff_session, ticket.id, NOW)

    with pytest.raises(ConflictError) as error:
        await ticket_actions.recall(
            db_session, s.staff_session, ticket.id, NOW + timedelta(minutes=6)
        )

    assert error.value.code == "ticket_expired"
    assert ticket.status == TicketStatus.EXPIRED


async def test_call_next_expires_old_no_shows(db_session: AsyncSession, s: Scenario) -> None:
    ticket = await called_ticket(db_session, s)
    await ticket_actions.no_show(db_session, s.staff_session, ticket.id, NOW)

    await queue.call_next(db_session, s.user, s.staff_session, NOW + timedelta(minutes=10))
    await db_session.refresh(ticket)

    assert ticket.status == TicketStatus.EXPIRED


@pytest.mark.parametrize(
    ("action", "status"),
    [
        (ticket_actions.complete, TicketStatus.CALLED),
        (ticket_actions.serve, TicketStatus.SERVED),
        (ticket_actions.no_show, TicketStatus.WAITING),
        (ticket_actions.recall, TicketStatus.WAITING),
    ],
)
async def test_invalid_status_changes_are_refused(
    db_session: AsyncSession, s: Scenario, action: object, status: TicketStatus
) -> None:
    ticket = (await join(db_session, s)).ticket
    ticket.status = status
    await db_session.flush()

    with pytest.raises(ConflictError) as error:
        await action(db_session, s.staff_session, ticket.id, NOW)  # type: ignore[operator]

    assert error.value.code == "invalid_ticket_status"


async def test_staff_cannot_touch_tickets_of_another_branch(
    db_session: AsyncSession, s: Scenario
) -> None:
    other = await make_branch(db_session)
    service = await make_service(db_session, other)
    foreign = await queue.join(db_session, other.slug, service.id, None, NOW)

    with pytest.raises(NotFoundError):
        await ticket_actions.serve(db_session, s.staff_session, foreign.ticket.id, NOW)


async def test_transfer_keeps_the_queue_position(db_session: AsyncSession, s: Scenario) -> None:
    early_b = await queue.join(
        db_session, s.branch.slug, s.accounts.id, None, NOW + timedelta(seconds=1)
    )
    late_b = await queue.join(
        db_session, s.branch.slug, s.accounts.id, None, NOW + timedelta(minutes=5)
    )
    ticket = await called_ticket(db_session, s)  # joined at NOW, so it is called first

    new_ticket = await ticket_actions.transfer(
        db_session, s.staff_session, ticket.id, s.accounts.id, NOW + timedelta(minutes=10)
    )

    assert ticket.status == TicketStatus.TRANSFERRED
    assert new_ticket.status == TicketStatus.WAITING
    assert new_ticket.code == "B-003"
    assert new_ticket.transferred_from_id == ticket.id
    assert new_ticket.device_token_hash == ticket.device_token_hash
    view = await queue.ticket_view(db_session, late_b.ticket)
    assert view.position == 3  # transferred customer (kept NOW), early B, then late B
    old_view = await queue.ticket_view(db_session, ticket)
    assert old_view.next_ticket_id == new_ticket.id
    assert early_b.ticket.status == TicketStatus.WAITING


async def test_transfer_to_the_same_service_is_refused(
    db_session: AsyncSession, s: Scenario
) -> None:
    ticket = await called_ticket(db_session, s)

    with pytest.raises(Exception, match="already in this service"):
        await ticket_actions.transfer(db_session, s.staff_session, ticket.id, s.general.id, NOW)


async def test_customer_can_leave(db_session: AsyncSession, s: Scenario) -> None:
    result = await join(db_session, s)

    ticket = await ticket_actions.leave(db_session, result.ticket.id, result.token, NOW)

    assert ticket.status == TicketStatus.LEFT


async def test_customer_actions_need_the_right_token(db_session: AsyncSession, s: Scenario) -> None:
    result = await join(db_session, s)

    with pytest.raises(UnauthorizedError):
        await ticket_actions.leave(db_session, result.ticket.id, "wrong-token", NOW)
    with pytest.raises(UnauthorizedError):
        await ticket_actions.more_time(db_session, result.ticket.id, None)


async def test_more_time_moves_back_three_places_once(
    db_session: AsyncSession, s: Scenario
) -> None:
    results = [await join(db_session, s, seconds=i) for i in range(5)]
    first = results[0]

    await ticket_actions.more_time(db_session, first.ticket.id, first.token)
    view = await queue.ticket_view(db_session, first.ticket)

    assert view.position == 4
    assert view.more_time_used
    with pytest.raises(ConflictError) as error:
        await ticket_actions.more_time(db_session, first.ticket.id, first.token)
    assert error.value.code == "more_time_used"


async def test_more_time_with_fewer_people_behind_goes_last(
    db_session: AsyncSession, s: Scenario
) -> None:
    first = await join(db_session, s, seconds=0)
    await join(db_session, s, seconds=1)

    await ticket_actions.more_time(db_session, first.ticket.id, first.token)

    assert (await queue.ticket_view(db_session, first.ticket)).position == 2


async def test_more_time_when_already_last_is_refused(
    db_session: AsyncSession, s: Scenario
) -> None:
    only = await join(db_session, s)

    with pytest.raises(ConflictError) as error:
        await ticket_actions.more_time(db_session, only.ticket.id, only.token)

    assert error.value.code == "already_last"
