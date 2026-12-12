"""Admin analytics and the daily CSV report."""

import csv
import io
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Branch
from app.repositories import analytics as repo
from app.schemas.analytics import (
    AnalyticsSummary,
    DayStats,
    Heatmap,
    HeatmapCell,
    ServiceStats,
    StaffStats,
)
from app.services import admin
from app.services.queue import service_day, utcnow

MAX_RANGE_DAYS = 366
CSV_COLUMNS = [
    "code",
    "service",
    "status",
    "joined",
    "called",
    "served",
    "finished",
    "wait_min",
    "service_min",
    "counter",
    "staff",
]


def _round(value: object) -> float | None:
    return None if value is None else round(float(value), 1)  # type: ignore[arg-type]


DEFAULT_RANGE_DAYS = 7


def resolve_range(
    branch: Branch, date_from: date | None, date_to: date | None, now: datetime | None = None
) -> tuple[date, date]:
    """Fill a missing range with the last 7 days (in the branch's time zone) and check it."""
    date_to = date_to or service_day(branch, now or utcnow())
    date_from = date_from or date_to - timedelta(days=DEFAULT_RANGE_DAYS - 1)
    if date_to < date_from:
        raise AppError("The end date is before the start date.", code="invalid_range")
    if (date_to - date_from).days >= MAX_RANGE_DAYS:
        raise AppError(f"Choose at most {MAX_RANGE_DAYS} days.", code="invalid_range")
    return date_from, date_to


async def summary(
    session: AsyncSession, branch_id: int, date_from: date | None, date_to: date | None
) -> AnalyticsSummary:
    branch = await admin.get_branch(session, branch_id)
    date_from, date_to = resolve_range(branch, date_from, date_to)
    totals = await repo.totals(session, branch_id, date_from, date_to)
    services = await repo.by_service(session, branch_id, date_from, date_to)
    days = await repo.by_day(session, branch_id, date_from, date_to)
    return AnalyticsSummary(
        branch_id=branch_id,
        date_from=date_from,
        date_to=date_to,
        total=totals.total,
        served=totals.served,
        no_show=totals.no_show,
        left=totals.left,
        transferred=totals.transferred,
        avg_wait_min=_round(totals.avg_wait),
        p90_wait_min=_round(totals.p90_wait),
        avg_service_min=_round(totals.avg_service),
        by_service=[
            ServiceStats(
                service_id=row.id,
                name_en=row.name_en,
                prefix=row.prefix,
                total=row.total,
                served=row.served,
                avg_wait_min=_round(row.avg_wait),
                avg_service_min=_round(row.avg_service),
            )
            for row in services
        ],
        by_day=[DayStats(day=row.service_day, total=row.total, served=row.served) for row in days],
    )


async def heatmap(
    session: AsyncSession, branch_id: int, date_from: date | None, date_to: date | None
) -> Heatmap:
    branch = await admin.get_branch(session, branch_id)
    date_from, date_to = resolve_range(branch, date_from, date_to)
    rows = await repo.heatmap(session, branch_id, branch.timezone, date_from, date_to)
    return Heatmap(
        branch_id=branch_id,
        date_from=date_from,
        date_to=date_to,
        cells=[
            HeatmapCell(weekday=int(row.weekday), hour=int(row.hour), count=row.count)
            for row in rows
        ],
    )


async def staff(
    session: AsyncSession, branch_id: int, date_from: date | None, date_to: date | None
) -> list[StaffStats]:
    branch = await admin.get_branch(session, branch_id)
    date_from, date_to = resolve_range(branch, date_from, date_to)
    rows = await repo.staff(session, branch_id, date_from, date_to)
    return [
        StaffStats(
            user_id=row.id,
            full_name=row.full_name,
            called=row.called,
            served=row.served,
            no_show=row.no_show,
            avg_service_min=_round(row.avg_service),
        )
        for row in rows
    ]


def safe_cell(value: str) -> str:
    """Stop spreadsheet apps from running a cell as a formula (CSV injection)."""
    if value and value[0] in "=+-@\t\r":
        return "'" + value
    return value


def _minutes(start: datetime | None, end: datetime | None) -> str:
    if start is None or end is None:
        return ""
    return f"{(end - start) / timedelta(minutes=1):.1f}"


async def daily_csv(session: AsyncSession, branch_id: int, day: date) -> tuple[Branch, str]:
    """One row per ticket of the day, times in the branch's time zone.

    Starts with a UTF-8 byte order mark so Excel shows Arabic names correctly.
    """
    branch = await admin.get_branch(session, branch_id)
    zone = ZoneInfo(branch.timezone)

    def local(value: datetime | None) -> str:
        return value.astimezone(zone).strftime("%H:%M:%S") if value else ""

    buffer = io.StringIO()
    buffer.write("﻿")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for ticket, service_name, counter_name, staff_name in await repo.day_tickets(
        session, branch_id, day
    ):
        writer.writerow(
            [
                ticket.code,
                safe_cell(service_name),
                ticket.status.value,
                local(ticket.created_at),
                local(ticket.called_at),
                local(ticket.served_at),
                local(ticket.finished_at),
                _minutes(ticket.created_at, ticket.called_at),
                _minutes(ticket.served_at, ticket.finished_at),
                safe_cell(counter_name or ""),
                safe_cell(staff_name or ""),
            ]
        )
    return branch, buffer.getvalue()
