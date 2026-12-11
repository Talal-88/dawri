"""Small helpers that insert test rows with sensible defaults."""

from datetime import UTC, date, datetime
from itertools import count

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Branch, BranchStatus, Counter, Service, Ticket, User, UserRole

_seq = count(1)


async def make_branch(session: AsyncSession, **overrides: object) -> Branch:
    n = next(_seq)
    values: dict[str, object] = {
        "name": f"Branch {n}",
        "slug": f"branch-{n}",
        "status": BranchStatus.OPEN,
    }
    values.update(overrides)
    branch = Branch(**values)
    session.add(branch)
    await session.flush()
    return branch


async def make_service(session: AsyncSession, branch: Branch, **overrides: object) -> Service:
    values: dict[str, object] = {
        "branch_id": branch.id,
        "name_en": "General",
        "name_ar": "خدمات عامة",
        "prefix": "A",
    }
    values.update(overrides)
    service = Service(**values)
    session.add(service)
    await session.flush()
    return service


async def make_counter(
    session: AsyncSession, branch: Branch, services: list[Service], **overrides: object
) -> Counter:
    values: dict[str, object] = {"branch_id": branch.id, "name": f"Counter {next(_seq)}"}
    values.update(overrides)
    counter = Counter(**values)
    counter.services = services
    session.add(counter)
    await session.flush()
    return counter


async def make_user(
    session: AsyncSession,
    *,
    password_hash: str = "not-a-real-hash",
    role: UserRole = UserRole.STAFF,
    **overrides: object,
) -> User:
    values: dict[str, object] = {
        "email": f"user{next(_seq)}@example.com",
        "full_name": "Test User",
        "password_hash": password_hash,
        "role": role,
    }
    values.update(overrides)
    user = User(**values)
    session.add(user)
    await session.flush()
    return user


async def make_ticket(
    session: AsyncSession, service: Service, number: int, **overrides: object
) -> Ticket:
    values: dict[str, object] = {
        "branch_id": service.branch_id,
        "service_id": service.id,
        "number": number,
        "code": f"{service.prefix}-{number:03d}",
        "service_day": date(2026, 12, 11),
        "priority_at": datetime.now(UTC),
    }
    values.update(overrides)
    ticket = Ticket(**values)
    session.add(ticket)
    await session.flush()
    return ticket
