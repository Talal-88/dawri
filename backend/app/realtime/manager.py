"""Per-worker registry of WebSocket connections and the fan-out of branch events to them."""

import asyncio
import contextlib
import time
from collections import defaultdict
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import Any, Literal

from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.models import Branch, Ticket
from app.db.session import SessionFactory
from app.realtime.events import BranchEvent
from app.repositories import tickets as tickets_repo
from app.schemas.queue import DisplayEntry, DisplaySnapshot, TicketPublic
from app.services import queue

logger = get_logger(__name__)

NEAR_POSITION = 3
SEND_TIMEOUT_SECONDS = 5.0

ConnectionKind = Literal["customer", "staff", "display"]
SessionProvider = Callable[[], AbstractAsyncContextManager[AsyncSession]]


@dataclass(eq=False)
class Connection:
    websocket: WebSocket
    kind: ConnectionKind
    branch_id: int
    ticket_id: int | None = None
    near_sent: bool = False
    last_seen: float = field(default_factory=time.monotonic)
    extra: dict[str, Any] = field(default_factory=dict)

    async def send(self, event_type: str, data: Any) -> bool:
        """Send one message. Returns False if the socket is gone or too slow."""
        message = {"type": event_type, "data": jsonable_encoder(data)}
        try:
            async with asyncio.timeout(SEND_TIMEOUT_SECONDS):
                await self.websocket.send_json(message)
        except Exception:  # noqa: BLE001 - any send failure means the client is gone
            return False
        return True


class ConnectionManager:
    def __init__(self, session_provider: SessionProvider = SessionFactory) -> None:
        self._by_branch: dict[int, set[Connection]] = defaultdict(set)
        self.session_provider = session_provider

    # ---- registry ----

    def add(self, connection: Connection) -> None:
        self._by_branch[connection.branch_id].add(connection)

    def remove(self, connection: Connection) -> None:
        connections = self._by_branch.get(connection.branch_id)
        if connections is not None:
            connections.discard(connection)
            if not connections:
                del self._by_branch[connection.branch_id]

    def connections(self, branch_id: int) -> list[Connection]:
        return list(self._by_branch.get(branch_id, ()))

    @property
    def count(self) -> int:
        return sum(len(c) for c in self._by_branch.values())

    # ---- snapshots ----

    @contextlib.asynccontextmanager
    async def _session(self) -> AsyncIterator[AsyncSession]:
        async with self.session_provider() as session:
            yield session

    async def customer_views(self, ticket_ids: list[int]) -> dict[int, TicketPublic]:
        async with self._session() as session:
            tickets = list(await session.scalars(select(Ticket).where(Ticket.id.in_(ticket_ids))))
            return await queue.ticket_views(session, tickets)

    async def display_snapshot(self, branch_id: int) -> DisplaySnapshot:
        async with self._session() as session:
            branch = await session.get(Branch, branch_id)
            assert branch is not None  # noqa: S101 - socket registered for an existing branch
            day = queue.service_day(branch, queue.utcnow())
            rows = await tickets_repo.recent_called(session, branch_id, day)
            return DisplaySnapshot(
                branch_name=branch.name,
                called=[
                    DisplayEntry(
                        code=t.code, counter_name=name, status=t.status, called_at=t.called_at
                    )
                    for t, name in rows
                ],
            )

    async def send_customer_update(self, connection: Connection) -> None:
        """Send the current ticket view to one customer (used on connect and on resync)."""
        assert connection.ticket_id is not None  # noqa: S101
        view = (await self.customer_views([connection.ticket_id])).get(connection.ticket_id)
        if view is not None:
            await self._customer_messages(connection, view, None)

    # ---- fan-out ----

    async def dispatch(self, event: BranchEvent) -> None:
        """Send what each connection in the branch needs to know about this event."""
        connections = self.connections(event.branch_id)
        if not connections:
            return

        customers = [c for c in connections if c.kind == "customer" and c.ticket_id]
        ticket_ids = [c.ticket_id for c in customers if c.ticket_id]
        views = await self.customer_views(ticket_ids) if ticket_ids else {}

        sends: list[Coroutine[Any, Any, object]] = []
        for connection in connections:
            if connection.kind == "customer" and connection.ticket_id in views:
                view = views[connection.ticket_id]
                sends.append(self._customer_messages(connection, view, event))
            elif connection.kind == "staff":
                sends.append(
                    self._send_or_drop(
                        connection,
                        "queue.changed",
                        {"service_ids": event.service_ids, "reason": event.reason},
                    )
                )
            elif connection.kind == "display" and event.called is not None:
                sends.append(
                    self._send_or_drop(
                        connection,
                        "display.called",
                        {"code": event.called.code, "counter_name": event.called.counter_name},
                    )
                )
        await asyncio.gather(*sends)

    async def _customer_messages(
        self, connection: Connection, view: TicketPublic, event: BranchEvent | None
    ) -> None:
        if not await self._send_or_drop(connection, "ticket.updated", view):
            return
        if (
            view.position is not None
            and view.position <= NEAR_POSITION
            and not connection.near_sent
        ):
            connection.near_sent = True
            await self._send_or_drop(connection, "ticket.near", {"position": view.position})
        if event is not None and event.called is not None and event.called.ticket_id == view.id:
            await self._send_or_drop(
                connection, "ticket.called", {"counter_name": event.called.counter_name}
            )

    async def _send_or_drop(self, connection: Connection, event_type: str, data: Any) -> bool:
        if await connection.send(event_type, data):
            return True
        logger.info("websocket_dropped", kind=connection.kind, branch_id=connection.branch_id)
        self.remove(connection)
        return False


manager = ConnectionManager()
