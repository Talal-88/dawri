"""Proof that "call next" is safe under concurrency.

20 staff members call "next" at the same time until 1,000 waiting tickets are used up. Every
ticket must be called exactly once: no duplicates and no skipped tickets.

Unlike the other database tests this one commits real data (each worker needs its own
connection and transaction), so it creates its own branch and deletes it at the end.
"""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select

from app.db.models import (
    Branch,
    BranchStatus,
    Counter,
    Service,
    StaffSession,
    Ticket,
    TicketStatus,
    User,
    UserRole,
)
from app.db.session import SessionFactory
from app.repositories import branches as branches_repo
from app.services import queue

pytestmark = [pytest.mark.integration, pytest.mark.concurrency]

STAFF = 20
TICKETS = 1_000


async def _create_scenario() -> tuple[int, list[int], list[int]]:
    """Commit a branch with one service, 20 staff at 20 counters and 1,000 waiting tickets."""
    tag = uuid.uuid4().hex[:8]
    now = datetime.now(UTC)
    async with SessionFactory() as session:
        branch = Branch(name="Load", slug=f"load-{tag}", status=BranchStatus.OPEN)
        service = Service(name_en="General", name_ar="عام", prefix="A")
        branch.services = [service]
        session.add(branch)
        await session.flush()

        user_ids = []
        for n in range(STAFF):
            counter = Counter(branch_id=branch.id, name=f"Counter {n + 1}", services=[service])
            user = User(
                email=f"load-{tag}-{n}@example.com",
                full_name=f"Staff {n}",
                password_hash="x",
                role=UserRole.STAFF,
                branch_id=branch.id,
            )
            session.add_all([counter, user])
            await session.flush()
            session.add(StaffSession(user_id=user.id, counter_id=counter.id))
            user_ids.append(user.id)

        day = queue.service_day(branch, now)
        tickets = [
            Ticket(
                branch_id=branch.id,
                service_id=service.id,
                number=n,
                code=queue.ticket_code("A", n),
                service_day=day,
                status=TicketStatus.WAITING,
                priority_at=now - timedelta(minutes=10) + timedelta(milliseconds=n),
            )
            for n in range(1, TICKETS + 1)
        ]
        session.add_all(tickets)
        await session.commit()
        return branch.id, user_ids, [t.id for t in tickets]


async def _cleanup(branch_id: int, user_ids: list[int]) -> None:
    async with SessionFactory() as session:
        await session.execute(delete(StaffSession).where(StaffSession.user_id.in_(user_ids)))
        await session.execute(delete(Branch).where(Branch.id == branch_id))
        await session.execute(delete(User).where(User.id.in_(user_ids)))
        await session.commit()


@pytest.fixture
async def scenario(migrated_db: None) -> AsyncIterator[tuple[int, list[int], list[int]]]:
    branch_id, user_ids, ticket_ids = await _create_scenario()
    yield branch_id, user_ids, ticket_ids
    await _cleanup(branch_id, user_ids)


async def _staff_worker(user_id: int, start: asyncio.Event) -> list[int]:
    """One staff member: call next, serve, repeat until nobody is waiting."""
    called: list[int] = []
    await start.wait()
    async with SessionFactory() as session:
        user = await session.get(User, user_id)
        assert user is not None
        while True:
            staff_session = await branches_repo.get_open_staff_session(session, user_id)
            assert staff_session is not None
            ticket = await queue.call_next(session, user, staff_session)
            if ticket is None:
                return called
            called.append(ticket.id)
            ticket.status = TicketStatus.SERVING
            await session.commit()


async def test_twenty_staff_calling_next_never_duplicate_or_skip(
    scenario: tuple[int, list[int], list[int]],
) -> None:
    branch_id, user_ids, ticket_ids = scenario
    start = asyncio.Event()
    workers = [asyncio.create_task(_staff_worker(uid, start)) for uid in user_ids]

    started = time.perf_counter()
    start.set()
    results = await asyncio.gather(*workers)
    elapsed = time.perf_counter() - started

    called = [ticket_id for worker in results for ticket_id in worker]
    duplicates = len(called) - len(set(called))
    skipped = set(ticket_ids) - set(called)
    print(  # reported in docs/EVALUATION.md
        f"\n{STAFF} staff called {len(called)} tickets in {elapsed:.2f}s "
        f"({len(called) / elapsed:.0f} calls/s); duplicates={duplicates} skipped={len(skipped)}; "
        f"per staff min={min(map(len, results))} max={max(map(len, results))}"
    )

    assert duplicates == 0
    assert not skipped
    assert len(called) == TICKETS
    assert sum(1 for worker in results if worker) > 1, "work should be spread across staff"

    async with SessionFactory() as session:
        still_waiting = await session.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.branch_id == branch_id, Ticket.status == TicketStatus.WAITING)
        )
    assert still_waiting == 0


async def test_concurrent_joins_get_unique_consecutive_numbers(migrated_db: None) -> None:
    tag = uuid.uuid4().hex[:8]
    async with SessionFactory() as session:
        branch = Branch(name="Join", slug=f"join-{tag}", status=BranchStatus.OPEN)
        branch.services = [Service(name_en="General", name_ar="عام", prefix="A")]
        session.add(branch)
        await session.commit()
        slug, service_id, branch_id = branch.slug, branch.services[0].id, branch.id

    async def join_once() -> int:
        async with SessionFactory() as session:
            result = await queue.join(session, slug, service_id, None)
            return result.ticket.number

    try:
        numbers = await asyncio.gather(*(join_once() for _ in range(100)))
        assert sorted(numbers) == list(range(1, 101))
    finally:
        async with SessionFactory() as session:
            await session.execute(delete(Branch).where(Branch.id == branch_id))
            await session.commit()
