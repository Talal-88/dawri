"""Admin analytics, heatmap, staff performance and the daily CSV report."""

import csv
import io
from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.db.models import Branch, TicketStatus, User, UserRole
from app.services.analytics import safe_cell
from tests.factories import make_branch, make_counter, make_service, make_ticket, make_user

DAY = date(2026, 12, 10)  # a Thursday


def at(hour: int, minute: int, day: date = DAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


def auth(user: User) -> dict[str, str]:
    token, _ = create_access_token(user.id, user.role.value)
    return {"Authorization": f"Bearer {token}"}


def test_csv_cells_cannot_start_a_formula() -> None:
    assert safe_cell("=SUM(A1)") == "'=SUM(A1)"
    assert safe_cell("+968") == "'+968"
    assert safe_cell("Counter 1") == "Counter 1"
    assert safe_cell("") == ""


@pytest.fixture
async def history(db_session: AsyncSession) -> tuple[Branch, User, User]:
    branch = await make_branch(db_session, timezone="Asia/Muscat")
    general = await make_service(db_session, branch, prefix="A", name_en="General")
    accounts = await make_service(db_session, branch, prefix="B", name_en="=HYPERLINK(1)")
    counter = await make_counter(db_session, branch, [general, accounts], name="Counter 1")
    staff = await make_user(db_session, branch_id=branch.id, full_name="Staff One")
    admin = await make_user(db_session, role=UserRole.ADMIN, branch_id=None)
    common = {"service_day": DAY, "called_by": staff.id, "counter_id": counter.id}
    await make_ticket(
        db_session,
        general,
        1,
        status=TicketStatus.SERVED,
        created_at=at(8, 0),
        called_at=at(8, 10),
        served_at=at(8, 11),
        finished_at=at(8, 16),
        **common,
    )
    await make_ticket(
        db_session,
        general,
        2,
        status=TicketStatus.SERVED,
        created_at=at(8, 5),
        called_at=at(8, 25),
        served_at=at(8, 26),
        finished_at=at(8, 36),
        **common,
    )
    await make_ticket(
        db_session,
        general,
        3,
        status=TicketStatus.NO_SHOW,
        created_at=at(9, 0),
        called_at=at(9, 30),
        finished_at=at(9, 31),
        **common,
    )
    await make_ticket(
        db_session,
        accounts,
        1,
        status=TicketStatus.LEFT,
        service_day=DAY,
        created_at=at(9, 10),
        finished_at=at(9, 12),
    )
    # The day before: outside the range.
    yesterday = DAY - timedelta(days=1)
    await make_ticket(
        db_session,
        general,
        1,
        status=TicketStatus.SERVED,
        service_day=yesterday,
        created_at=at(8, 0, yesterday),
        called_at=at(9, 0, yesterday),
        served_at=at(9, 0, yesterday),
        finished_at=at(10, 0, yesterday),
        called_by=staff.id,
    )
    return branch, admin, staff


pytestmark = pytest.mark.integration


async def test_summary(api_client: AsyncClient, history: tuple[Branch, User, User]) -> None:
    branch, admin, _ = history
    response = await api_client.get(
        "/api/v1/admin/analytics/summary",
        params={"branch_id": branch.id, "from": DAY.isoformat(), "to": DAY.isoformat()},
        headers=auth(admin),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["total"], body["served"], body["no_show"], body["left"]) == (4, 2, 1, 1)
    assert body["avg_wait_min"] == 20.0  # waits of 10, 20 and 30 minutes
    assert body["p90_wait_min"] == 28.0
    assert body["avg_service_min"] == 7.5  # 5 and 10 minutes
    general, accounts = body["by_service"]
    assert (general["prefix"], general["total"], general["served"]) == ("A", 3, 2)
    assert general["avg_service_min"] == 7.5
    assert (accounts["total"], accounts["avg_wait_min"]) == (1, None)
    assert body["by_day"] == [{"day": DAY.isoformat(), "total": 4, "served": 2}]


async def test_heatmap_uses_the_branch_time_zone(
    api_client: AsyncClient, history: tuple[Branch, User, User]
) -> None:
    branch, admin, _ = history
    response = await api_client.get(
        "/api/v1/admin/analytics/heatmap",
        params={"branch_id": branch.id, "from": DAY.isoformat(), "to": DAY.isoformat()},
        headers=auth(admin),
    )

    # 08:00 and 09:00 UTC are 12:00 and 13:00 in Muscat.
    assert response.json()["cells"] == [
        {"weekday": 4, "hour": 12, "count": 2},
        {"weekday": 4, "hour": 13, "count": 2},
    ]


async def test_staff_performance(
    api_client: AsyncClient, history: tuple[Branch, User, User]
) -> None:
    branch, admin, staff = history
    response = await api_client.get(
        "/api/v1/admin/analytics/staff",
        params={"branch_id": branch.id, "from": DAY.isoformat(), "to": DAY.isoformat()},
        headers=auth(admin),
    )

    assert response.json() == [
        {
            "user_id": staff.id,
            "full_name": "Staff One",
            "called": 3,
            "served": 2,
            "no_show": 1,
            "avg_service_min": 7.5,
        }
    ]


async def test_daily_csv(api_client: AsyncClient, history: tuple[Branch, User, User]) -> None:
    branch, admin, _ = history
    response = await api_client.get(
        "/api/v1/admin/reports/daily.csv",
        params={"branch_id": branch.id, "day": DAY.isoformat()},
        headers=auth(admin),
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        f'filename="dawri-{branch.slug}-2026-12-10.csv"' in response.headers["content-disposition"]
    )
    assert response.content.startswith("﻿".encode())
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0][:3] == ["code", "service", "status"]
    assert len(rows) == 5
    first = dict(zip(rows[0], rows[1], strict=True))
    assert first["code"] == "A-001"
    assert first["joined"] == "12:00:00"
    assert (first["wait_min"], first["service_min"]) == ("10.0", "5.0")
    assert (first["counter"], first["staff"]) == ("Counter 1", "Staff One")
    left = next(row for row in rows if row[0] == "B-001")
    assert left[1] == "'=HYPERLINK(1)"
    assert left[7] == ""


async def test_ranges_and_permissions(
    api_client: AsyncClient, history: tuple[Branch, User, User]
) -> None:
    branch, admin, staff = history
    url = "/api/v1/admin/analytics/summary"

    reversed_range = await api_client.get(
        url,
        params={"branch_id": branch.id, "from": "2026-12-10", "to": "2026-12-01"},
        headers=auth(admin),
    )
    too_long = await api_client.get(
        url,
        params={"branch_id": branch.id, "from": "2024-01-01", "to": "2026-12-01"},
        headers=auth(admin),
    )
    default = await api_client.get(url, params={"branch_id": branch.id}, headers=auth(admin))
    as_staff = await api_client.get(url, params={"branch_id": branch.id}, headers=auth(staff))
    missing = await api_client.get(url, params={"branch_id": 999999}, headers=auth(admin))

    assert reversed_range.json()["error"]["code"] == "invalid_range"
    assert too_long.status_code == 400
    assert default.status_code == 200
    body = default.json()
    assert (date.fromisoformat(body["date_to"]) - date.fromisoformat(body["date_from"])).days == 6
    assert as_staff.status_code == 403
    assert missing.status_code == 404
