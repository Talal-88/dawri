"""Fan-out of branch events to connected sockets."""

import contextlib
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from fastapi import WebSocket
from sqlalchemy.ext.asyncio import AsyncSession

from app.realtime import broker
from app.realtime.broker import LocalBroker
from app.realtime.events import BranchEvent, CalledInfo
from app.realtime.manager import Connection, ConnectionManager
from app.services import queue, staff_sessions, ticket_actions
from tests.factories import make_branch, make_counter, make_service, make_user
from tests.fakes import FakeWebSocket

NOW = datetime(2026, 12, 12, 7, 0, tzinfo=UTC)


def connect(
    manager: ConnectionManager, kind: str, branch_id: int = 1, **kwargs: object
) -> FakeWebSocket:
    socket = FakeWebSocket(fail_sends=bool(kwargs.pop("fail_sends", False)))
    manager.add(Connection(cast(WebSocket, socket), kind, branch_id, **kwargs))  # type: ignore[arg-type]
    return socket


def session_provider_for(db: AsyncSession):  # type: ignore[no-untyped-def]
    @contextlib.asynccontextmanager
    async def provider() -> AsyncIterator[AsyncSession]:
        yield db

    return provider


async def test_staff_and_display_get_their_own_messages() -> None:
    manager = ConnectionManager()
    staff = connect(manager, "staff")
    display = connect(manager, "display")
    other_branch = connect(manager, "staff", branch_id=2)
    called = CalledInfo(ticket_id=5, code="A-005", counter_name="Counter 1", service_id=1)

    await manager.dispatch(
        BranchEvent(branch_id=1, service_ids=[1], reason="call_next", called=called)
    )

    assert staff.sent == [
        {"type": "queue.changed", "data": {"service_ids": [1], "reason": "call_next"}}
    ]
    assert display.sent == [
        {"type": "display.called", "data": {"code": "A-005", "counter_name": "Counter 1"}}
    ]
    assert other_branch.sent == []


async def test_display_ignores_events_without_a_call() -> None:
    manager = ConnectionManager()
    display = connect(manager, "display")

    await manager.dispatch(BranchEvent(branch_id=1, service_ids=[1], reason="join"))

    assert display.sent == []


async def test_dead_sockets_are_dropped() -> None:
    manager = ConnectionManager()
    connect(manager, "staff", fail_sends=True)
    healthy = connect(manager, "staff")

    await manager.dispatch(BranchEvent(branch_id=1, service_ids=[1], reason="join"))

    assert manager.count == 1
    assert healthy.types() == ["queue.changed"]


def test_removing_the_last_connection_forgets_the_branch() -> None:
    manager = ConnectionManager()
    socket = FakeWebSocket()
    connection = Connection(cast(WebSocket, socket), "staff", 7)
    manager.add(connection)
    manager.remove(connection)
    manager.remove(connection)

    assert manager.connections(7) == []
    assert manager.count == 0


@pytest.mark.integration
async def test_customers_get_position_updates_near_and_called(db_session: AsyncSession) -> None:
    manager = ConnectionManager(session_provider_for(db_session))
    previous = broker.set_broker(LocalBroker(manager.dispatch))
    try:
        branch = await make_branch(db_session)
        service = await make_service(db_session, branch)
        counter = await make_counter(db_session, branch, [service], name="Counter 2")
        user = await make_user(db_session, branch_id=branch.id)
        staff_session = await staff_sessions.start(db_session, user, counter.id)
        tickets = [
            await queue.join(db_session, branch.slug, service.id, None, NOW + timedelta(seconds=i))
            for i in range(5)
        ]
        last = tickets[-1].ticket
        socket = connect(manager, "customer", branch.id, ticket_id=last.id)

        async def serve_next(step: int) -> None:
            at = NOW + timedelta(minutes=step)
            called = await queue.call_next(db_session, user, staff_session, at)
            assert called is not None
            await ticket_actions.serve(db_session, staff_session, called.id, at)

        def last_position() -> int | None:
            updates = [m for m in socket.sent if m["type"] == "ticket.updated"]
            return updates[-1]["data"]["position"]

        await serve_next(1)
        assert last_position() == 4
        assert "ticket.near" not in socket.types()

        await serve_next(2)
        assert last_position() == 3
        assert socket.types().count("ticket.near") == 1
        updates = [m for m in socket.sent if m["type"] == "ticket.updated"]
        assert updates[-1]["data"]["now_serving"] == "A-002"

        await serve_next(3)
        await serve_next(4)
        assert last_position() == 1
        assert socket.types().count("ticket.near") == 1

        await queue.call_next(db_session, user, staff_session, NOW + timedelta(minutes=5))
        assert socket.sent[-1] == {"type": "ticket.called", "data": {"counter_name": "Counter 2"}}
    finally:
        broker.set_broker(previous)


@pytest.mark.integration
async def test_batched_views_match_single_views(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    general = await make_service(db_session, branch, prefix="A")
    accounts = await make_service(db_session, branch, prefix="B")
    results = [
        await queue.join(db_session, branch.slug, service.id, None, NOW + timedelta(seconds=i))
        for i, service in enumerate([general, accounts, general, accounts, general])
    ]
    tickets = [r.ticket for r in results]

    batched = await queue.ticket_views(db_session, tickets)

    assert [batched[t.id].position for t in tickets] == [1, 1, 2, 2, 3]
    for ticket in tickets:
        assert batched[ticket.id] == await queue.ticket_view(db_session, ticket)
