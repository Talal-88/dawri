"""Branch, service and counter queries."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Branch, Counter, Service, StaffSession


async def get_by_slug(session: AsyncSession, slug: str) -> Branch | None:
    return await session.scalar(
        select(Branch).where(Branch.slug == slug).options(selectinload(Branch.services))
    )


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
