"""Ticket queries, including the row locking used by "call next"."""

from collections.abc import Collection, Sequence
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    ACTIVE_TICKET_STATUSES,
    Branch,
    Counter,
    DailyCounter,
    Service,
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


async def list_missed(session: AsyncSession, counter_id: int, since: datetime) -> list[Ticket]:
    """No-show tickets of this counter that can still be recalled (newest first)."""
    rows = await session.scalars(
        select(Ticket)
        .where(
            Ticket.counter_id == counter_id,
            Ticket.status == TicketStatus.NO_SHOW,
            Ticket.finished_at >= since,
        )
        .order_by(Ticket.finished_at.desc())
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


# ---- Batched lookups used to build many customer views at once ----


async def services_by_id(session: AsyncSession, ids: Collection[int]) -> dict[int, Service]:
    rows = await session.scalars(select(Service).where(Service.id.in_(ids)))
    return {service.id: service for service in rows}


async def branch_slugs(session: AsyncSession, ids: Collection[int]) -> dict[int, str]:
    rows = await session.execute(select(Branch.id, Branch.slug).where(Branch.id.in_(ids)))
    return {row.id: row.slug for row in rows}


async def waiting_positions(session: AsyncSession, ticket_ids: Collection[int]) -> dict[int, int]:
    """Queue position (1 = next) of each waiting ticket, from one window-function query."""
    if not ticket_ids:
        return {}
    wanted = select(Ticket.service_id, Ticket.service_day).where(Ticket.id.in_(ticket_ids))
    ranked = (
        select(
            Ticket.id,
            func.row_number()
            .over(
                partition_by=(Ticket.service_id, Ticket.service_day),
                order_by=(Ticket.priority_at, Ticket.id),
            )
            .label("position"),
        )
        .where(
            Ticket.status == TicketStatus.WAITING,
            tuple_(Ticket.service_id, Ticket.service_day).in_(wanted),
        )
        .subquery()
    )
    rows = await session.execute(
        select(ranked.c.id, ranked.c.position).where(ranked.c.id.in_(ticket_ids))
    )
    return {row.id: int(row.position) for row in rows}


async def open_counters_by_service(
    session: AsyncSession, service_ids: Collection[int]
) -> dict[int, int]:
    rows = await session.execute(
        select(
            counter_services.c.service_id,
            func.count(func.distinct(StaffSession.counter_id)).label("counters"),
        )
        .select_from(StaffSession)
        .join(Counter, Counter.id == StaffSession.counter_id)
        .join(counter_services, counter_services.c.counter_id == Counter.id)
        .where(
            StaffSession.ended_at.is_(None),
            Counter.is_active.is_(True),
            counter_services.c.service_id.in_(service_ids),
        )
        .group_by(counter_services.c.service_id)
    )
    return {row.service_id: int(row.counters) for row in rows}


async def now_serving(
    session: AsyncSession, service_ids: Collection[int], days: Collection[date]
) -> dict[tuple[int, date], str]:
    """Code of the last ticket called per service and day."""
    rows = await session.execute(
        select(Ticket.service_id, Ticket.service_day, Ticket.code)
        .ext(distinct_on(Ticket.service_id, Ticket.service_day))
        .where(
            Ticket.service_id.in_(service_ids),
            Ticket.service_day.in_(days),
            Ticket.called_at.is_not(None),
        )
        .order_by(Ticket.service_id, Ticket.service_day, Ticket.called_at.desc())
    )
    return {(row.service_id, row.service_day): row.code for row in rows}


async def counter_names(session: AsyncSession, ids: Collection[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = await session.execute(select(Counter.id, Counter.name).where(Counter.id.in_(ids)))
    return {row.id: row.name for row in rows}


async def transfer_successors(session: AsyncSession, ids: Collection[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = await session.execute(
        select(Ticket.id, Ticket.transferred_from_id).where(Ticket.transferred_from_id.in_(ids))
    )
    return {row.transferred_from_id: row.id for row in rows}


async def recent_called(
    session: AsyncSession, branch_id: int, day: date, limit: int = 8
) -> list[tuple[Ticket, str | None]]:
    """Tickets currently called or being served, newest first, with their counter name."""
    rows = await session.execute(
        select(Ticket, Counter.name)
        .outerjoin(Counter, Counter.id == Ticket.counter_id)
        .where(
            Ticket.branch_id == branch_id,
            Ticket.service_day == day,
            Ticket.status.in_([TicketStatus.CALLED, TicketStatus.SERVING]),
        )
        .order_by(Ticket.called_at.desc())
        .limit(limit)
    )
    return [(row[0], row[1]) for row in rows]


async def recent_service_minutes(
    session: AsyncSession,
    service_ids: Collection[int],
    since: datetime,
    per_service: int,
    max_minutes: float,
) -> dict[int, tuple[float, int]]:
    """Sum and count of the latest real service times (minutes, each capped) of each service."""
    if not service_ids:
        return {}
    minutes = func.least(
        func.extract("epoch", Ticket.finished_at - Ticket.served_at) / 60, max_minutes
    )
    ranked = (
        select(
            Ticket.service_id,
            minutes.label("minutes"),
            func.row_number()
            .over(partition_by=Ticket.service_id, order_by=Ticket.finished_at.desc())
            .label("rank"),
        )
        .where(
            Ticket.service_id.in_(service_ids),
            Ticket.status == TicketStatus.SERVED,
            Ticket.served_at.is_not(None),
            Ticket.finished_at >= since,
        )
        .subquery()
    )
    rows = await session.execute(
        select(ranked.c.service_id, func.sum(ranked.c.minutes), func.count())
        .where(ranked.c.rank <= per_service)
        .group_by(ranked.c.service_id)
    )
    return {row[0]: (float(row[1]), int(row[2])) for row in rows}
