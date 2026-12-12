"""Every staff action is written to the audit log in the same transaction."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog
from app.services import queue, staff_sessions, ticket_actions
from tests.factories import make_branch, make_counter, make_service, make_user

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 12, 7, 0, tzinfo=UTC)


async def actions(db: AsyncSession) -> list[tuple[str, int | None, str | None]]:
    rows = await db.scalars(select(AuditLog).order_by(AuditLog.id))
    return [(row.action, row.actor_user_id, row.payload.get("code")) for row in rows]


async def test_staff_actions_are_audited(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    general = await make_service(db_session, branch, prefix="A")
    accounts = await make_service(db_session, branch, prefix="B")
    counter = await make_counter(db_session, branch, [general, accounts], name="Counter 9")
    user = await make_user(db_session, branch_id=branch.id)
    staff_session = await staff_sessions.start(db_session, user, counter.id)
    first = await queue.join(db_session, branch.slug, general.id, None, NOW)
    second = await queue.join(db_session, branch.slug, general.id, None, NOW + timedelta(seconds=1))

    await queue.call_next(db_session, user, staff_session, NOW)
    await ticket_actions.recall(db_session, staff_session, first.ticket.id, NOW)
    await ticket_actions.no_show(db_session, staff_session, first.ticket.id, NOW)
    await queue.call_next(db_session, user, staff_session, NOW)
    await ticket_actions.serve(db_session, staff_session, second.ticket.id, NOW)
    await ticket_actions.transfer(db_session, staff_session, second.ticket.id, accounts.id, NOW)
    await staff_sessions.end(db_session, user)

    assert await actions(db_session) == [
        ("session_start", user.id, None),
        ("call_next", user.id, "A-001"),
        ("recall", user.id, "A-001"),
        ("no_show", user.id, "A-001"),
        ("call_next", user.id, "A-002"),
        ("serve", user.id, "A-002"),
        ("transfer", user.id, "A-002"),
        ("session_end", user.id, None),
    ]
    transfer = (
        await db_session.scalars(select(AuditLog).where(AuditLog.action == "transfer"))
    ).one()
    assert transfer.payload == {
        "code": "A-002",
        "counter": "Counter 9",
        "to_service": "B",
        "new_code": "B-001",
    }


async def test_customer_actions_are_audited_without_an_actor(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    first = await queue.join(db_session, branch.slug, service.id, None, NOW)
    await queue.join(db_session, branch.slug, service.id, None, NOW + timedelta(seconds=1))

    await ticket_actions.more_time(db_session, first.ticket.id, first.token)
    await ticket_actions.leave(db_session, first.ticket.id, first.token, NOW)

    assert await actions(db_session) == [
        ("customer_more_time", None, "A-001"),
        ("customer_left", None, "A-001"),
    ]
