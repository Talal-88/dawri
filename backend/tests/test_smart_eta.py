"""Waiting time learned from recent real service times."""

import math
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Service, TicketStatus
from app.services import queue
from app.services.eta import PRIOR_WEIGHT, blended_minutes
from tests.factories import make_branch, make_service, make_ticket


def test_blend_starts_at_the_default() -> None:
    assert blended_minutes(5, 0.0, 0) == 5


def test_blend_moves_towards_the_measured_time() -> None:
    # 20 customers took 10 minutes each; the default of 5 counts as PRIOR_WEIGHT customers.
    assert blended_minutes(5, 200.0, 20) == (200 + PRIOR_WEIGHT * 5) / (20 + PRIOR_WEIGHT)
    assert blended_minutes(5, 200.0, 20) == 9  # (200 + 25) / 25


async def served(
    session: AsyncSession, service: Service, number: int, minutes: float, finished: datetime
) -> None:
    await make_ticket(
        session,
        service,
        number,
        status=TicketStatus.SERVED,
        service_day=(finished - timedelta(days=1)).date(),
        served_at=finished - timedelta(minutes=minutes),
        finished_at=finished,
    )


@pytest.mark.integration
async def test_estimate_uses_recent_service_times(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch, default_service_min=5)
    other = await make_service(db_session, branch, prefix="B", default_service_min=5)
    now = datetime.now(UTC)
    for number in range(1, 4):
        await served(db_session, service, number, 11, now - timedelta(hours=number))
    # Cut down to 60 minutes: nobody pressed "complete" for hours.
    await served(db_session, service, 4, 300, now - timedelta(hours=5))
    # Too old, and another service: both ignored.
    await served(db_session, service, 5, 1, now - timedelta(days=20))
    await served(db_session, other, 1, 1, now - timedelta(hours=1))

    tickets = [
        (await queue.join(db_session, branch.slug, service.id, None)).ticket for _ in range(3)
    ]
    view = await queue.ticket_view(db_session, tickets[2])

    minutes = (3 * 11 + 60 + PRIOR_WEIGHT * 5) / (4 + PRIOR_WEIGHT)  # about 13.1
    assert view.people_ahead == 2
    assert view.estimated_wait_min == 27  # ceil(2 x 13.1) with no open counter
    services = await queue.list_services(db_session, branch.slug)
    by_id = {s.id: s for s in services}
    assert by_id[service.id].estimated_wait_min == math.ceil(3 * minutes)
    assert by_id[other.id].estimated_wait_min == 0
