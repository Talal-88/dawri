"""Ticket queries, including the row locking used by "call next"."""

from collections.abc import Sequence
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    ACTIVE_TICKET_STATUSES,
    Counter,
    DailyCounter,
    StaffSession,
    Ticket,
    TicketStatus,
    counter_services,
)


async def next_ticket_number(session: AsyncSession, service_id: int, day: date) -> int:
    """Atomically take the next number for a service on a day.

    INSERT ... ON CONFLICT DO UPDATE locks the counter row until the transaction ends, so two
    concurrent joins can never receive the same number.
    """
    statement = (
        insert(DailyCounter)
        .values(service_id=service_id, day=day, last_number=1)
        .on_conflict_do_update(
            index_elements=[DailyCounter.service_id, DailyCounter.day],
            set_={"last_number": DailyCounter.last_number + 1},
        )
        .returning(DailyCounter.last_number)
    )
    number: int = (await session.execute(statement)).scalar_one()
    return number


async def lock_next_waiting(
    session: AsyncSession, service_ids: Sequence[int], day: date
) -> Ticket | None:
    """Lock and return the oldest waiting ticket among the services.

    SKIP LOCKED makes a concurrent caller pass over a row another transaction has locked and
    take the next one, so each caller gets a different ticket without waiting.
    """
    if not service_ids:
        return None
    statement = (
        select(Ticket)
        .where(
            Ticket.status == TicketStatus.WAITING,
            Ticket.service_id.in_(service_ids),
            Ticket.service_day == day,
        )
        .order_by(Ticket.priority_at, Ticket.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    return await session.scalar(statement)


async def get_for_update(session: AsyncSession, ticket_id: int) -> Ticket | None:
    return await session.scalar(select(Ticket).where(Ticket.id == ticket_id).with_for_update())


async def find_active_by_device(
    session: AsyncSession, branch_id: int, device_token_hash: str
) -> Ticket | None:
    return await session.scalar(
        select(Ticket).where(
            Ticket.branch_id == branch_id,
            Ticket.device_token_hash == device_token_hash,
            Ticket.status.in_(ACTIVE_TICKET_STATUSES),
        )
    )


async def count_ahead(session: AsyncSession, ticket: Ticket) -> int:
    """Number of waiting tickets of the same service in front of this one."""
    count = await session.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(
            Ticket.service_id == ticket.service_id,
            Ticket.service_day == ticket.service_day,
            Ticket.status == TicketStatus.WAITING,
            tuple_(Ticket.priority_at, Ticket.id) < tuple_(ticket.priority_at, ticket.id),
        )
    )
    return count or 0


async def count_waiting(session: AsyncSession, service_id: int, day: date) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(
            Ticket.service_id == service_id,
            Ticket.service_day == day,
            Ticket.status == TicketStatus.WAITING,
        )
    )
    return count or 0


async def waiting_behind(session: AsyncSession, ticket: Ticket, limit: int) -> list[Ticket]:
    """The next `limit` waiting tickets behind this one, in queue order."""
    rows = await session.scalars(
        select(Ticket)
        .where(
            Ticket.service_id == ticket.service_id,
            Ticket.service_day == ticket.service_day,
            Ticket.status == TicketStatus.WAITING,
            tuple_(Ticket.priority_at, Ticket.id) > tuple_(ticket.priority_at, ticket.id),
        )
        .order_by(Ticket.priority_at, Ticket.id)
        .limit(limit)
    )
    return list(rows)


async def list_waiting(
    session: AsyncSession, service_ids: Sequence[int], day: date
) -> list[Ticket]:
    if not service_ids:
        return []
    rows = await session.scalars(
        select(Ticket)
        .where(
            Ticket.service_id.in_(service_ids),
            Ticket.service_day == day,
            Ticket.status == TicketStatus.WAITING,
        )
        .order_by(Ticket.priority_at, Ticket.id)
    )
    return list(rows)


async def current_for_counter(session: AsyncSession, counter_id: int) -> Ticket | None:
    return await session.scalar(
        select(Ticket)
        .where(
            Ticket.counter_id == counter_id,
            Ticket.status.in_([TicketStatus.CALLED, TicketStatus.SERVING]),
        )
        .order_by(Ticket.called_at.desc())
        .limit(1)
    )


async def last_called_code(session: AsyncSession, service_id: int, day: date) -> str | None:
    return await session.scalar(
        select(Ticket.code)
        .where(
            Ticket.service_id == service_id,
            Ticket.service_day == day,
            Ticket.called_at.is_not(None),
        )
        .order_by(Ticket.called_at.desc())
        .limit(1)
    )


async def transferred_child_id(session: AsyncSession, ticket_id: int) -> int | None:
    return await session.scalar(select(Ticket.id).where(Ticket.transferred_from_id == ticket_id))


async def count_open_counters(session: AsyncSession, service_id: int) -> int:
    """Counters that handle the service and have a staff member working at them."""
    count = await session.scalar(
        select(func.count(func.distinct(StaffSession.counter_id)))
        .select_from(StaffSession)
        .join(Counter, Counter.id == StaffSession.counter_id)
        .join(counter_services, counter_services.c.counter_id == Counter.id)
        .where(
            StaffSession.ended_at.is_(None),
            Counter.is_active.is_(True),
            counter_services.c.service_id == service_id,
        )
    )
    return count or 0


async def expire_no_shows(
    session: AsyncSession, branch_id: int, now: datetime, hold_min: int
) -> int:
    """Expire no-show tickets whose hold time has passed. Returns how many were expired."""
    result = await session.execute(
        update(Ticket)
        .where(
            Ticket.branch_id == branch_id,
            Ticket.status == TicketStatus.NO_SHOW,
            Ticket.finished_at < now - timedelta(minutes=hold_min),
        )
        .values(status=TicketStatus.EXPIRED)
        .execution_options(synchronize_session=False)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]
