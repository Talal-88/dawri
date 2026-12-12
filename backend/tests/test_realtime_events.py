"""Queue changes publish one event after they commit, and publishing never breaks a request."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.realtime import broker
from app.realtime.broker import RecordingBroker
from app.realtime.events import BranchEvent
from app.services import queue, staff_sessions, ticket_actions
from tests.factories import make_branch, make_counter, make_service, make_user

NOW = datetime(2026, 12, 12, 7, 0, tzinfo=UTC)


class BrokenBroker:
    async def publish(self, event: BranchEvent) -> None:
        raise ConnectionError("redis is down")


async def test_publish_failure_is_swallowed() -> None:
    previous = broker.set_broker(BrokenBroker())
    try:
        await broker.publish(1, [2], "join")
    finally:
        broker.set_broker(previous)


async def test_publish_builds_the_event(recorded_events: RecordingBroker) -> None:
    await broker.publish(3, {2, 1}, "transfer")

    assert recorded_events.events == [
        BranchEvent(branch_id=3, service_ids=[1, 2], reason="transfer")
    ]
    assert recorded_events.events[0].channel == "branch:3"


@pytest.mark.integration
async def test_each_change_publishes_one_event(
    db_session: AsyncSession, recorded_events: RecordingBroker
) -> None:
    branch = await make_branch(db_session)
    general = await make_service(db_session, branch, prefix="A")
    accounts = await make_service(db_session, branch, prefix="B")
    counter = await make_counter(db_session, branch, [general, accounts], name="Counter 3")
    user = await make_user(db_session, branch_id=branch.id)

    staff_session = await staff_sessions.start(db_session, user, counter.id)
    first = await queue.join(db_session, branch.slug, general.id, None, NOW)
    second = await queue.join(db_session, branch.slug, general.id, None, NOW + timedelta(seconds=1))
    await ticket_actions.more_time(db_session, first.ticket.id, first.token)
    await queue.call_next(db_session, user, staff_session, NOW)
    await ticket_actions.serve(db_session, staff_session, second.ticket.id, NOW)
    await ticket_actions.transfer(db_session, staff_session, second.ticket.id, accounts.id, NOW)
    await ticket_actions.leave(db_session, first.ticket.id, first.token, NOW)
    await staff_sessions.end(db_session, user)

    events = recorded_events.events
    assert [e.reason for e in events] == [
        "counter_opened",
        "join",
        "join",
        "more_time",
        "call_next",
        "serve",
        "transfer",
        "leave",
        "counter_closed",
    ]
    assert all(e.branch_id == branch.id for e in events)
    call = events[4]
    assert call.called is not None
    assert (call.called.code, call.called.counter_name) == ("A-002", "Counter 3")
    assert events[6].service_ids == sorted([general.id, accounts.id])
