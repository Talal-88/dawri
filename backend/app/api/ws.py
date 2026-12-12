"""WebSocket endpoints. Each socket gets a snapshot on connect, then live events.

Close codes: 4401 bad credentials, 4403 not allowed, 4404 unknown resource, 4408 the client
stopped answering the heartbeat.
The server sends {"type": "ping"} every HEARTBEAT_SECONDS. Messages from the client:
{"type": "pong"} and {"type": "resync"} (send a full snapshot again).
"""

import asyncio
import contextlib
import json
import time
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import SessionDep
from app.core.security import InvalidTokenError, decode_access_token, ticket_token_matches
from app.db.models import Ticket, UserRole
from app.realtime.manager import Connection, manager
from app.repositories import branches as branches_repo
from app.repositories import users as users_repo

router = APIRouter(prefix="/ws", tags=["websockets"])

CLOSE_UNAUTHORIZED = 4401
CLOSE_FORBIDDEN = 4403
CLOSE_NOT_FOUND = 4404
CLOSE_TIMEOUT = 4408

HEARTBEAT_SECONDS = 25.0
IDLE_TIMEOUT_SECONDS = 60.0


async def receive_loop(connection: Connection, on_resync: Callable[[], Awaitable[None]]) -> None:
    """Read client messages until the socket closes. Any message counts as a sign of life."""
    while True:
        text = await connection.websocket.receive_text()
        connection.last_seen = time.monotonic()
        try:
            message = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(message, dict) and message.get("type") == "resync":
            await on_resync()


async def serve_connection(
    connection: Connection, on_connect: Callable[[], Awaitable[None]]
) -> None:
    """Register the socket, send the first snapshot and keep it open until the client leaves."""
    manager.add(connection)
    heartbeat_task = asyncio.create_task(heartbeat(connection))
    try:
        await on_connect()
        await receive_loop(connection, on_connect)
    except (WebSocketDisconnect, RuntimeError):
        # RuntimeError: the socket was already closed by the heartbeat.
        pass
    finally:
        heartbeat_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat_task
        manager.remove(connection)


async def heartbeat(connection: Connection) -> None:
    """Ping the client regularly and close sockets that stopped answering (dead mobile links)."""
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        if time.monotonic() - connection.last_seen > IDLE_TIMEOUT_SECONDS:
            manager.remove(connection)
            with contextlib.suppress(Exception):
                await connection.websocket.close(code=CLOSE_TIMEOUT)
            return
        await connection.send("ping", None)


async def _release(session: AsyncSession) -> None:
    """End the read transaction so the socket does not hold a database connection."""
    await session.commit()


@router.websocket("/tickets/{ticket_id}")
async def ticket_socket(
    websocket: WebSocket,
    ticket_id: int,
    session: SessionDep,
    token: str | None = Query(default=None),
) -> None:
    await websocket.accept()
    ticket = await session.get(Ticket, ticket_id)
    if ticket is None:
        await websocket.close(code=CLOSE_NOT_FOUND)
        return
    if token is None or not ticket_token_matches(token, ticket.device_token_hash):
        await websocket.close(code=CLOSE_UNAUTHORIZED)
        return
    branch_id = ticket.branch_id
    await _release(session)

    connection = Connection(websocket, "customer", branch_id, ticket_id=ticket_id)
    await serve_connection(connection, lambda: manager.send_customer_update(connection))


@router.websocket("/staff")
async def staff_socket(
    websocket: WebSocket,
    session: SessionDep,
    token: str | None = Query(default=None),
) -> None:
    await websocket.accept()
    try:
        payload = decode_access_token(token or "")
    except InvalidTokenError:
        await websocket.close(code=CLOSE_UNAUTHORIZED)
        return
    user = await users_repo.get_by_id(session, payload.user_id)
    if user is None or not user.is_active:
        await websocket.close(code=CLOSE_UNAUTHORIZED)
        return
    if user.role not in (UserRole.STAFF, UserRole.ADMIN):
        await websocket.close(code=CLOSE_FORBIDDEN)
        return
    staff_session = await branches_repo.get_open_staff_session(session, user.id)
    branch_id = staff_session.counter.branch_id if staff_session else user.branch_id
    if branch_id is None:
        await websocket.close(code=CLOSE_FORBIDDEN)
        return
    await _release(session)

    connection = Connection(websocket, "staff", branch_id, extra={"user_id": user.id})

    async def hello() -> None:
        await connection.send("queue.changed", {"service_ids": [], "reason": "connected"})

    await serve_connection(connection, hello)


@router.websocket("/display/{slug}")
async def display_socket(websocket: WebSocket, slug: str, session: SessionDep) -> None:
    await websocket.accept()
    branch = await branches_repo.get_by_slug(session, slug)
    if branch is None:
        await websocket.close(code=CLOSE_NOT_FOUND)
        return
    branch_id = branch.id
    await _release(session)

    connection = Connection(websocket, "display", branch_id)

    async def snapshot() -> None:
        await connection.send("display.snapshot", await manager.display_snapshot(branch_id))

    await serve_connection(connection, snapshot)
