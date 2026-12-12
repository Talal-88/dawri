"""Queries for the admin area."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import AuditLog, Branch, Counter, Service, StaffSession, User


async def list_branches(session: AsyncSession) -> list[Branch]:
    return list(await session.scalars(select(Branch).order_by(Branch.name)))


async def slug_taken(session: AsyncSession, slug: str, exclude_id: int | None = None) -> bool:
    query = select(Branch.id).where(Branch.slug == slug)
    if exclude_id is not None:
        query = query.where(Branch.id != exclude_id)
    return await session.scalar(query) is not None


async def list_services(session: AsyncSession, branch_id: int) -> list[Service]:
    return list(
        await session.scalars(
            select(Service).where(Service.branch_id == branch_id).order_by(Service.prefix)
        )
    )


async def prefix_taken(
    session: AsyncSession, branch_id: int, prefix: str, exclude_id: int | None = None
) -> bool:
    query = select(Service.id).where(Service.branch_id == branch_id, Service.prefix == prefix)
    if exclude_id is not None:
        query = query.where(Service.id != exclude_id)
    return await session.scalar(query) is not None


async def list_counters(session: AsyncSession, branch_id: int) -> list[Counter]:
    return list(
        await session.scalars(
            select(Counter)
            .where(Counter.branch_id == branch_id)
            .options(selectinload(Counter.services))
            .order_by(Counter.name)
        )
    )


async def get_counter(session: AsyncSession, counter_id: int) -> Counter | None:
    return await session.scalar(
        select(Counter).where(Counter.id == counter_id).options(selectinload(Counter.services))
    )


async def counter_name_taken(
    session: AsyncSession, branch_id: int, name: str, exclude_id: int | None = None
) -> bool:
    query = select(Counter.id).where(Counter.branch_id == branch_id, Counter.name == name)
    if exclude_id is not None:
        query = query.where(Counter.id != exclude_id)
    return await session.scalar(query) is not None


async def services_in_branch(
    session: AsyncSession, branch_id: int, service_ids: list[int]
) -> list[Service]:
    if not service_ids:
        return []
    return list(
        await session.scalars(
            select(Service).where(Service.branch_id == branch_id, Service.id.in_(service_ids))
        )
    )


async def open_sessions_for_counter(session: AsyncSession, counter_id: int) -> list[StaffSession]:
    return list(
        await session.scalars(
            select(StaffSession).where(
                StaffSession.counter_id == counter_id, StaffSession.ended_at.is_(None)
            )
        )
    )


async def open_sessions_for_user(session: AsyncSession, user_id: int) -> list[StaffSession]:
    return list(
        await session.scalars(
            select(StaffSession).where(
                StaffSession.user_id == user_id, StaffSession.ended_at.is_(None)
            )
        )
    )


async def list_users(session: AsyncSession, branch_id: int | None = None) -> list[User]:
    query = select(User).order_by(User.full_name)
    if branch_id is not None:
        query = query.where(User.branch_id == branch_id)
    return list(await session.scalars(query))


async def email_taken(session: AsyncSession, email: str) -> bool:
    return await session.scalar(select(User.id).where(User.email == email)) is not None


async def audit_page(
    session: AsyncSession,
    *,
    branch_id: int | None,
    action: str | None,
    before_id: int | None,
    limit: int,
) -> list[tuple[AuditLog, str | None]]:
    query = (
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .order_by(AuditLog.id.desc())
        .limit(limit)
    )
    if branch_id is not None:
        query = query.where(AuditLog.branch_id == branch_id)
    if action:
        query = query.where(AuditLog.action == action)
    if before_id is not None:
        query = query.where(AuditLog.id < before_id)
    rows = await session.execute(query)
    return [(row[0], row[1]) for row in rows]
