"""Branch, service and counter queries."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Branch, Counter, Service, StaffSession


async def get_by_slug(session: AsyncSession, slug: str) -> Branch | None:
    return await session.scalar(
        select(Branch).where(Branch.slug == slug).options(selectinload(Branch.services))
    )


async def get_with_services(session: AsyncSession, branch_id: int) -> Branch | None:
    return await session.scalar(
        select(Branch).where(Branch.id == branch_id).options(selectinload(Branch.services))
    )


async def list_counters(session: AsyncSession, branch_id: int) -> list[Counter]:
    rows = await session.scalars(
        select(Counter)
        .where(Counter.branch_id == branch_id, Counter.is_active.is_(True))
        .options(selectinload(Counter.services))
        .order_by(Counter.name)
    )
    return list(rows)


async def open_sessions_by_counter(
    session: AsyncSession, branch_id: int
) -> dict[int, StaffSession]:
    """Open staff sessions in the branch, with the staff member loaded, keyed by counter."""
    rows = await session.scalars(
        select(StaffSession)
        .join(Counter, Counter.id == StaffSession.counter_id)
        .where(Counter.branch_id == branch_id, StaffSession.ended_at.is_(None))
        .options(selectinload(StaffSession.user))
    )
    return {s.counter_id: s for s in rows}


async def get_service(session: AsyncSession, service_id: int) -> Service | None:
    return await session.get(Service, service_id)


async def get_counter_with_services(session: AsyncSession, counter_id: int) -> Counter | None:
    return await session.scalar(
        select(Counter).where(Counter.id == counter_id).options(selectinload(Counter.services))
    )


async def get_open_staff_session(session: AsyncSession, user_id: int) -> StaffSession | None:
    return await session.scalar(
        select(StaffSession)
        .where(StaffSession.user_id == user_id, StaffSession.ended_at.is_(None))
        .options(selectinload(StaffSession.counter).selectinload(Counter.services))
    )


async def get_open_session_for_counter(
    session: AsyncSession, counter_id: int
) -> StaffSession | None:
    return await session.scalar(
        select(StaffSession).where(
            StaffSession.counter_id == counter_id, StaffSession.ended_at.is_(None)
        )
    )
