"""Changes to a single ticket by staff (recall, serve, ...) or by its customer (leave, more time).

Each action checks the current status first, so an invalid change (for example serving a ticket
that already left) returns 409 instead of corrupting the queue.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError, UnauthorizedError
from app.core.security import ticket_token_matches
from app.db.models import Branch, StaffSession, Ticket, TicketStatus
from app.realtime import broker
from app.realtime.events import CalledInfo
from app.repositories import branches as branches_repo
from app.repositories import tickets as tickets_repo
from app.services import audit
from app.services.queue import service_day, ticket_code, utcnow

MORE_TIME_POSITIONS = 3


async def _lock_ticket(session: AsyncSession, ticket_id: int) -> Ticket:
    ticket = await tickets_repo.get_for_update(session, ticket_id)
    if ticket is None:
        raise NotFoundError(f"Ticket {ticket_id} does not exist.", code="ticket_not_found")
    return ticket


def _log(
    session: AsyncSession,
    staff_session: StaffSession,
    action: str,
    ticket: Ticket,
    **payload: object,
) -> None:
    audit.record(
        session,
        action,
        actor_user_id=staff_session.user_id,
        branch_id=ticket.branch_id,
        ticket=ticket,
        counter=staff_session.counter.name,
        **payload,
    )


def _require_status(ticket: Ticket, allowed: Iterable[TicketStatus], action: str) -> None:
    allowed = set(allowed)
    if ticket.status not in allowed:
        raise ConflictError(
            f"Cannot {action} ticket {ticket.code} because it is {ticket.status.value}.",
            code="invalid_ticket_status",
            details={"status": ticket.status.value, "allowed": sorted(s.value for s in allowed)},
        )


async def _staff_ticket(
    session: AsyncSession, staff_session: StaffSession, ticket_id: int
) -> Ticket:
    ticket = await _lock_ticket(session, ticket_id)
    if ticket.branch_id != staff_session.counter.branch_id:
        raise NotFoundError(f"Ticket {ticket_id} does not exist.", code="ticket_not_found")
    return ticket


# ---- Staff actions ----


async def recall(
    session: AsyncSession, staff_session: StaffSession, ticket_id: int, now: datetime | None = None
) -> Ticket:
    """Call the same ticket again, also a no-show that is still inside its hold time."""
    now = now or utcnow()
    ticket = await _staff_ticket(session, staff_session, ticket_id)
    if ticket.status == TicketStatus.NO_SHOW:
        branch = await session.get(Branch, ticket.branch_id)
        assert branch is not None  # noqa: S101 - enforced by foreign keys
        held_until = (ticket.finished_at or now) + timedelta(minutes=branch.no_show_hold_min)
        if now > held_until:
            ticket.status = TicketStatus.EXPIRED
            _log(session, staff_session, "expire", ticket)
            await session.commit()
            await broker.publish(ticket.branch_id, [ticket.service_id], "expire")
            raise ConflictError("The hold time for this ticket has passed.", code="ticket_expired")
    _require_status(ticket, [TicketStatus.CALLED, TicketStatus.NO_SHOW], "recall")
    ticket.status = TicketStatus.CALLED
    ticket.counter_id = staff_session.counter_id
    ticket.called_by = staff_session.user_id
    ticket.called_at = now
    ticket.finished_at = None
    ticket.recall_count += 1
    _log(session, staff_session, "recall", ticket, recall_count=ticket.recall_count)
    await session.commit()
    called = CalledInfo(
        ticket_id=ticket.id,
        code=ticket.code,
        counter_name=staff_session.counter.name,
        service_id=ticket.service_id,
    )
    await broker.publish(ticket.branch_id, [ticket.service_id], "recall", called)
    return ticket


async def serve(
    session: AsyncSession, staff_session: StaffSession, ticket_id: int, now: datetime | None = None
) -> Ticket:
    ticket = await _staff_ticket(session, staff_session, ticket_id)
    _require_status(ticket, [TicketStatus.CALLED], "serve")
    ticket.status = TicketStatus.SERVING
    ticket.served_at = now or utcnow()
    _log(session, staff_session, "serve", ticket)
    await session.commit()
    await broker.publish(ticket.branch_id, [ticket.service_id], "serve")
    return ticket


async def complete(
    session: AsyncSession, staff_session: StaffSession, ticket_id: int, now: datetime | None = None
) -> Ticket:
    ticket = await _staff_ticket(session, staff_session, ticket_id)
    _require_status(ticket, [TicketStatus.SERVING], "complete")
    ticket.status = TicketStatus.SERVED
    ticket.finished_at = now or utcnow()
    _log(session, staff_session, "complete", ticket)
    await session.commit()
    await broker.publish(ticket.branch_id, [ticket.service_id], "complete")
    return ticket


async def no_show(
    session: AsyncSession, staff_session: StaffSession, ticket_id: int, now: datetime | None = None
) -> Ticket:
    """The customer did not come. The ticket is held (can be recalled) until the hold time ends."""
    ticket = await _staff_ticket(session, staff_session, ticket_id)
    _require_status(ticket, [TicketStatus.CALLED], "mark as no-show")
    ticket.status = TicketStatus.NO_SHOW
    ticket.finished_at = now or utcnow()
    _log(session, staff_session, "no_show", ticket)
    await session.commit()
    await broker.publish(ticket.branch_id, [ticket.service_id], "no_show")
    return ticket


async def transfer(
    session: AsyncSession,
    staff_session: StaffSession,
    ticket_id: int,
    target_service_id: int,
    now: datetime | None = None,
) -> Ticket:
    """Move a customer to another service without sending them to the back of the line.

    The old ticket is closed as "transferred" and a new waiting ticket is created in the target
    service with a new number but the original queue position time.
    """
    now = now or utcnow()
    ticket = await _staff_ticket(session, staff_session, ticket_id)
    _require_status(
        ticket, [TicketStatus.WAITING, TicketStatus.CALLED, TicketStatus.SERVING], "transfer"
    )
    target = await branches_repo.get_service(session, target_service_id)
    if target is None or target.branch_id != ticket.branch_id or not target.is_active:
        raise NotFoundError("This service does not exist in this branch.", code="service_not_found")
    if target.id == ticket.service_id:
        raise AppError("The ticket is already in this service.", code="same_service")

    branch = await session.get(Branch, ticket.branch_id)
    assert branch is not None  # noqa: S101 - enforced by foreign keys
    ticket.status = TicketStatus.TRANSFERRED
    ticket.finished_at = now
    await session.flush()  # frees the device's "one active ticket" slot

    day = service_day(branch, now)
    number = await tickets_repo.next_ticket_number(session, target.id, day)
    new_ticket = Ticket(
        branch_id=ticket.branch_id,
        service_id=target.id,
        number=number,
        code=ticket_code(target.prefix, number),
        service_day=day,
        status=TicketStatus.WAITING,
        device_token_hash=ticket.device_token_hash,
        priority_at=ticket.priority_at,
        transferred_from_id=ticket.id,
    )
    session.add(new_ticket)
    await session.flush()
    _log(
        session,
        staff_session,
        "transfer",
        ticket,
        to_service=target.prefix,
        new_code=new_ticket.code,
    )
    await session.commit()
    await broker.publish(ticket.branch_id, [ticket.service_id, target.id], "transfer")
    return new_ticket


# ---- Customer actions (authorised by the ticket token) ----


async def get_owned_ticket(session: AsyncSession, ticket_id: int, token: str | None) -> Ticket:
    ticket = await session.get(Ticket, ticket_id)
    if ticket is None:
        raise NotFoundError(f"Ticket {ticket_id} does not exist.", code="ticket_not_found")
    if token is None or not ticket_token_matches(token, ticket.device_token_hash):
        raise UnauthorizedError(
            "This ticket belongs to another device.", code="invalid_ticket_token"
        )
    return ticket


async def leave(
    session: AsyncSession, ticket_id: int, token: str | None, now: datetime | None = None
) -> Ticket:
    await get_owned_ticket(session, ticket_id, token)
    ticket = await _lock_ticket(session, ticket_id)
    _require_status(
        ticket, [TicketStatus.WAITING, TicketStatus.CALLED, TicketStatus.NO_SHOW], "leave with"
    )
    ticket.status = TicketStatus.LEFT
    ticket.finished_at = now or utcnow()
    audit.record(
        session, "customer_left", actor_user_id=None, branch_id=ticket.branch_id, ticket=ticket
    )
    await session.commit()
    await broker.publish(ticket.branch_id, [ticket.service_id], "leave")
    return ticket


async def more_time(session: AsyncSession, ticket_id: int, token: str | None) -> Ticket:
    """Move back a few positions, once per ticket, instead of losing the turn."""
    await get_owned_ticket(session, ticket_id, token)
    ticket = await _lock_ticket(session, ticket_id)
    _require_status(ticket, [TicketStatus.WAITING], "ask for more time for")
    if ticket.more_time_used:
        raise ConflictError("You already asked for more time once.", code="more_time_used")

    behind = await tickets_repo.waiting_behind(session, ticket, MORE_TIME_POSITIONS)
    if not behind:
        raise ConflictError("You are already last in line.", code="already_last")
    # Go just after the ticket that is N places behind (or the last one if fewer are waiting).
    ticket.priority_at = behind[-1].priority_at + timedelta(microseconds=1)
    ticket.more_time_used = True
    audit.record(
        session, "customer_more_time", actor_user_id=None, branch_id=ticket.branch_id, ticket=ticket
    )
    await session.commit()
    await broker.publish(ticket.branch_id, [ticket.service_id], "more_time")
    return ticket
