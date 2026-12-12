"""WebSocket endpoints, driven with an in-memory socket."""

import asyncio
import json
import time
from datetime import UTC, datetime
from typing import cast

import pytest
from fastapi import WebSocket
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import ws
from app.core.security import create_access_token
from app.realtime.manager import Connection, ConnectionManager
from app.services import queue
from tests.factories import make_branch, make_service, make_user
from tests.fakes import FakeWebSocket
from tests.test_realtime_manager import session_provider_for

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 12, 7, 0, tzinfo=UTC)


@pytest.fixture
def manager(db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> ConnectionManager:
    test_manager = ConnectionManager(session_provider_for(db_session))
    monkeypatch.setattr(ws, "manager", test_manager)
    return test_manager


def as_ws(socket: FakeWebSocket) -> WebSocket:
    return cast(WebSocket, socket)


async def test_customer_socket_sends_a_snapshot_and_answers_resync(
    db_session: AsyncSession, manager: ConnectionManager
) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    joined = await queue.join(db_session, branch.slug, service.id, None, NOW)
    socket = FakeWebSocket(incoming=[json.dumps({"type": "resync"}), "not json"])

    task = asyncio.create_task(
        ws.ticket_socket(as_ws(socket), joined.ticket.id, db_session, token=joined.token)
    )
    await socket.wait_for_messages(3)
    assert manager.count == 1
    socket.disconnect()
    await asyncio.wait_for(task, 5)

    # First in line: the snapshot is followed by "almost your turn", sent only once.
    assert socket.types() == ["ticket.updated", "ticket.near", "ticket.updated"]
    assert socket.sent[0]["data"]["code"] == "A-001"
    assert manager.count == 0


async def test_customer_socket_rejects_a_wrong_token(
    db_session: AsyncSession, manager: ConnectionManager
) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    joined = await queue.join(db_session, branch.slug, service.id, None, NOW)
    socket = FakeWebSocket()

    await ws.ticket_socket(as_ws(socket), joined.ticket.id, db_session, token="wrong")

    assert socket.close_code == ws.CLOSE_UNAUTHORIZED
    assert manager.count == 0


async def test_customer_socket_unknown_ticket(
    db_session: AsyncSession, manager: ConnectionManager
) -> None:
    socket = FakeWebSocket()
    await ws.ticket_socket(as_ws(socket), 999_999, db_session, token="t")
    assert socket.close_code == ws.CLOSE_NOT_FOUND


async def test_staff_socket_needs_a_valid_token(
    db_session: AsyncSession, manager: ConnectionManager
) -> None:
    socket = FakeWebSocket()
    await ws.staff_socket(as_ws(socket), db_session, token="not-a-jwt")
    assert socket.close_code == ws.CLOSE_UNAUTHORIZED


async def test_staff_socket_connects_for_staff(
    db_session: AsyncSession, manager: ConnectionManager
) -> None:
    branch = await make_branch(db_session)
    user = await make_user(db_session, branch_id=branch.id)
    token, _ = create_access_token(user.id, user.role.value)
    socket = FakeWebSocket()

    task = asyncio.create_task(ws.staff_socket(as_ws(socket), db_session, token=token))
    await socket.wait_for_messages(1)
    assert manager.connections(branch.id)[0].kind == "staff"
    socket.disconnect()
    await asyncio.wait_for(task, 5)

    assert socket.types() == ["queue.changed"]


async def test_display_socket(db_session: AsyncSession, manager: ConnectionManager) -> None:
    branch = await make_branch(db_session, name="Main branch")
    missing = FakeWebSocket()
    await ws.display_socket(as_ws(missing), "no-such-branch", db_session)
    assert missing.close_code == ws.CLOSE_NOT_FOUND

    socket = FakeWebSocket()
    task = asyncio.create_task(ws.display_socket(as_ws(socket), branch.slug, db_session))
    await socket.wait_for_messages(1)
    socket.disconnect()
    await asyncio.wait_for(task, 5)

    assert socket.sent == [
        {"type": "display.snapshot", "data": {"branch_name": "Main branch", "called": []}}
    ]


async def test_heartbeat_pings_then_closes_a_silent_socket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ws, "HEARTBEAT_SECONDS", 0.01)
    monkeypatch.setattr(ws, "IDLE_TIMEOUT_SECONDS", 0.05)
    socket = FakeWebSocket()
    connection = Connection(as_ws(socket), "display", 1)

    await asyncio.wait_for(ws.heartbeat(connection), 5)

    assert "ping" in socket.types()
    assert socket.close_code == ws.CLOSE_TIMEOUT
    assert time.monotonic() - connection.last_seen > 0.05
