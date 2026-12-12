"""Aggregate queries over tickets for admin analytics.

Days are ticket service days, which are already in the branch's time zone. Waiting time is
joining to being called; service time is serve to complete.
"""

from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Row, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Counter, Service, Ticket, TicketStatus, User

WAIT_MIN = func.extract("epoch", Ticket.called_at - Ticket.created_at) / 60
SERVICE_MIN = func.extract("epoch", Ticket.finished_at - Ticket.served_at) / 60
MISSED = (TicketStatus.NO_SHOW, TicketStatus.EXPIRED)


def _in_range(branch_id: int, date_from: date, date_to: date) -> ColumnElement[bool]:
    return and_(
        Ticket.branch_id == branch_id,
        Ticket.service_day >= date_from,
        Ticket.service_day <= date_to,
    )


def _count(condition: ColumnElement[bool]) -> ColumnElement[int]:
    return func.count().filter(condition)


def _served_service_min() -> ColumnElement[Any]:
    return func.avg(SERVICE_MIN).filter(
        Ticket.status == TicketStatus.SERVED, Ticket.served_at.is_not(None)
    )


async def totals(session: AsyncSession, branch_id: int, date_from: date, date_to: date) -> Row[Any]:
    query = select(
        func.count().label("total"),
        _count(Ticket.status == TicketStatus.SERVED).label("served"),
        _count(Ticket.status.in_(MISSED)).label("no_show"),
        _count(Ticket.status == TicketStatus.LEFT).label("left"),
        _count(Ticket.status == TicketStatus.TRANSFERRED).label("transferred"),
        func.avg(WAIT_MIN).label("avg_wait"),
        func.percentile_cont(0.9).within_group(WAIT_MIN).label("p90_wait"),
        _served_service_min().label("avg_service"),
    ).where(_in_range(branch_id, date_from, date_to))
    return (await session.execute(query)).one()


async def by_service(
    session: AsyncSession, branch_id: int, date_from: date, date_to: date
) -> Sequence[Row[Any]]:
    query = (
        select(
            Service.id,
            Service.name_en,
            Service.prefix,
            func.count(Ticket.id).label("total"),
            func.count(Ticket.id).filter(Ticket.status == TicketStatus.SERVED).label("served"),
            func.avg(WAIT_MIN).label("avg_wait"),
            _served_service_min().label("avg_service"),
        )
        .join(
            Ticket, and_(Ticket.service_id == Service.id, _in_range(branch_id, date_from, date_to))
        )
        .group_by(Service.id)
        .order_by(Service.prefix)
    )
    return (await session.execute(query)).all()


async def by_day(
    session: AsyncSession, branch_id: int, date_from: date, date_to: date
) -> Sequence[Row[date, int, int]]:
    query = (
        select(
            Ticket.service_day,
            func.count().label("total"),
            _count(Ticket.status == TicketStatus.SERVED).label("served"),
        )
        .where(_in_range(branch_id, date_from, date_to))
        .group_by(Ticket.service_day)
        .order_by(Ticket.service_day)
    )
    return (await session.execute(query)).all()


async def heatmap(
    session: AsyncSession, branch_id: int, timezone: str, date_from: date, date_to: date
) -> Sequence[Row[int, int, int]]:
    local = func.timezone(timezone, Ticket.created_at)
    weekday = func.extract("isodow", local).label("weekday")
    hour = func.extract("hour", local).label("hour")
    query = (
        select(weekday, hour, func.count().label("count"))
        .where(_in_range(branch_id, date_from, date_to))
        .group_by(weekday, hour)
        .order_by(weekday, hour)
    )
    return (await session.execute(query)).all()


async def staff(
    session: AsyncSession, branch_id: int, date_from: date, date_to: date
) -> Sequence[Row[Any]]:
    query = (
        select(
            User.id,
            User.full_name,
            func.count().label("called"),
            _count(Ticket.status == TicketStatus.SERVED).label("served"),
            _count(Ticket.status.in_(MISSED)).label("no_show"),
            _served_service_min().label("avg_service"),
        )
        .join(User, User.id == Ticket.called_by)
        .where(_in_range(branch_id, date_from, date_to))
        .group_by(User.id)
        .order_by(func.count().desc(), User.full_name)
    )
    return (await session.execute(query)).all()


async def day_tickets(
    session: AsyncSession, branch_id: int, day: date
) -> Sequence[Row[Ticket, str, str | None, str | None]]:
    query = (
        select(Ticket, Service.name_en, Counter.name, User.full_name)
        .join(Service, Service.id == Ticket.service_id)
        .outerjoin(Counter, Counter.id == Ticket.counter_id)
        .outerjoin(User, User.id == Ticket.called_by)
        .where(_in_range(branch_id, day, day))
        .order_by(Ticket.created_at, Ticket.id)
    )
    return (await session.execute(query)).all()
