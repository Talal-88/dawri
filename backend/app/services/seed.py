"""Demo data for development and demonstrations. Safe to run more than once."""

from dataclasses import dataclass, field
from datetime import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import hash_password
from app.db.models import Branch, BranchStatus, Counter, Service, User, UserRole
from app.repositories import users as users_repo

DEMO_BRANCH_SLUG = "demo"

DEMO_SERVICES = [
    # prefix, English name, Arabic name, average minutes per customer
    ("A", "General Services", "الخدمات العامة", 5.0),
    ("B", "Accounts and Payments", "الحسابات والمدفوعات", 8.0),
    ("C", "Cards and Loans", "البطاقات والقروض", 12.0),
]

DEMO_COUNTERS = [
    ("Counter 1", ["A", "B"]),
    ("Counter 2", ["A", "B", "C"]),
    ("Counter 3", ["C"]),
]


@dataclass
class SeedReport:
    created: list[str] = field(default_factory=list)
    existing: list[str] = field(default_factory=list)

    def note(self, created: bool, label: str) -> None:
        (self.created if created else self.existing).append(label)


async def _get_or_create_branch(session: AsyncSession, report: SeedReport) -> Branch:
    branch = await session.scalar(
        select(Branch)
        .where(Branch.slug == DEMO_BRANCH_SLUG)
        .options(selectinload(Branch.services), selectinload(Branch.counters))
    )
    created = branch is None
    if branch is None:
        branch = Branch(
            name="Dawri Demo Branch",
            slug=DEMO_BRANCH_SLUG,
            timezone="Asia/Muscat",
            status=BranchStatus.OPEN,
            no_show_hold_min=5,
            services=[],
            counters=[],
        )
        session.add(branch)
        await session.flush()
    report.note(created, f"branch {DEMO_BRANCH_SLUG}")
    return branch


async def _ensure_services(
    session: AsyncSession, branch: Branch, report: SeedReport
) -> dict[str, Service]:
    by_prefix = {service.prefix: service for service in branch.services}
    for prefix, name_en, name_ar, minutes in DEMO_SERVICES:
        created = prefix not in by_prefix
        if created:
            service = Service(
                name_en=name_en,
                name_ar=name_ar,
                prefix=prefix,
                opens_at=time(8, 0),
                closes_at=time(14, 0),
                default_service_min=minutes,
            )
            branch.services.append(service)
            by_prefix[prefix] = service
        report.note(created, f"service {prefix}")
    await session.flush()
    return by_prefix


async def _ensure_counters(
    session: AsyncSession, branch: Branch, services: dict[str, Service], report: SeedReport
) -> None:
    existing = {counter.name for counter in branch.counters}
    for name, prefixes in DEMO_COUNTERS:
        created = name not in existing
        if created:
            counter = Counter(name=name, services=[services[p] for p in prefixes])
            branch.counters.append(counter)
        report.note(created, name.lower())
    await session.flush()


async def _ensure_user(
    session: AsyncSession,
    report: SeedReport,
    *,
    email: str,
    full_name: str,
    role: UserRole,
    password: str,
    branch: Branch,
) -> None:
    user = await users_repo.get_by_email(session, email)
    created = user is None
    if user is None:
        session.add(
            User(
                email=email,
                full_name=full_name,
                role=role,
                password_hash=hash_password(password),
                branch_id=branch.id,
            )
        )
    report.note(created, f"user {email}")


async def seed_demo(
    session: AsyncSession, *, admin_password: str, staff_password: str
) -> SeedReport:
    report = SeedReport()
    branch = await _get_or_create_branch(session, report)
    services = await _ensure_services(session, branch, report)
    await _ensure_counters(session, branch, services, report)
    await _ensure_user(
        session,
        report,
        email="admin@dawri.test",
        full_name="Demo Admin",
        role=UserRole.ADMIN,
        password=admin_password,
        branch=branch,
    )
    for n in (1, 2):
        await _ensure_user(
            session,
            report,
            email=f"staff{n}@dawri.test",
            full_name=f"Demo Staff {n}",
            role=UserRole.STAFF,
            password=staff_password,
            branch=branch,
        )
    await session.commit()
    return report
