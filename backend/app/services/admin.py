"""Admin rules: manage branches, services, counters and staff accounts.

Nothing that tickets or the audit log point to is deleted: services, counters and users are
deactivated instead. Every change is written to the audit log in the same transaction.
"""

from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError
from app.core.security import hash_password
from app.db.models import Branch, BranchStatus, Counter, Service, User, UserRole
from app.realtime import broker
from app.repositories import admin as admin_repo
from app.schemas.admin import (
    BranchAdmin,
    BranchCreate,
    BranchUpdate,
    CounterCreate,
    CounterUpdate,
    ServiceCreate,
    ServiceUpdate,
    UserCreate,
    UserUpdate,
)
from app.services import audit
from app.services.queue import utcnow


def join_url(branch: Branch) -> str:
    return f"{get_settings().public_app_url.rstrip('/')}/b/{branch.slug}"


def branch_admin(branch: Branch) -> BranchAdmin:
    return BranchAdmin(
        id=branch.id,
        name=branch.name,
        slug=branch.slug,
        timezone=branch.timezone,
        status=branch.status,
        no_show_hold_min=branch.no_show_hold_min,
        join_url=join_url(branch),
        created_at=branch.created_at,
    )


async def _commit(session: AsyncSession, message: str, code: str) -> None:
    """Commit, turning a unique-constraint race into the same 409 as the pre-check."""
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError(message, code=code) from exc


def _changes(model: Any, data: dict[str, Any]) -> dict[str, Any]:
    """Apply the fields that changed and return them (for the audit log)."""
    changed = {}
    for field, value in data.items():
        if getattr(model, field) != value:
            setattr(model, field, value)
            changed[field] = str(value) if value is not None else None
    return changed


# ---- Branches ----


async def get_branch(session: AsyncSession, branch_id: int) -> Branch:
    branch = await session.get(Branch, branch_id)
    if branch is None:
        raise NotFoundError("This branch does not exist.", code="branch_not_found")
    return branch


async def create_branch(session: AsyncSession, actor: User, data: BranchCreate) -> Branch:
    if await admin_repo.slug_taken(session, data.slug):
        raise ConflictError("Another branch already uses this link name.", code="slug_taken")
    branch = Branch(**data.model_dump(), status=BranchStatus.CLOSED)
    session.add(branch)
    await session.flush()
    audit.record(
        session, "branch_created", actor_user_id=actor.id, branch_id=branch.id, slug=branch.slug
    )
    await _commit(session, "Another branch already uses this link name.", "slug_taken")
    return branch


async def update_branch(
    session: AsyncSession, actor: User, branch_id: int, data: BranchUpdate
) -> Branch:
    branch = await get_branch(session, branch_id)
    values = data.model_dump(exclude_unset=True, exclude_none=True)
    if "slug" in values and await admin_repo.slug_taken(session, values["slug"], branch.id):
        raise ConflictError("Another branch already uses this link name.", code="slug_taken")
    changed = _changes(branch, values)
    if changed:
        audit.record(
            session, "branch_updated", actor_user_id=actor.id, branch_id=branch.id, **changed
        )
        await _commit(session, "Another branch already uses this link name.", "slug_taken")
    return branch


async def set_branch_status(
    session: AsyncSession, actor: User, branch_id: int, status: BranchStatus
) -> Branch:
    branch = await get_branch(session, branch_id)
    if branch.status != status:
        previous = branch.status
        branch.status = status
        audit.record(
            session,
            "branch_status",
            actor_user_id=actor.id,
            branch_id=branch.id,
            status=status.value,
            previous=previous.value,
        )
        await session.commit()
        await broker.publish(branch.id, [], "branch_status")
    return branch


# ---- Services ----


async def get_service(session: AsyncSession, service_id: int) -> Service:
    service = await session.get(Service, service_id)
    if service is None:
        raise NotFoundError("This service does not exist.", code="service_not_found")
    return service


async def create_service(
    session: AsyncSession, actor: User, branch_id: int, data: ServiceCreate
) -> Service:
    await get_branch(session, branch_id)
    if await admin_repo.prefix_taken(session, branch_id, data.prefix):
        raise ConflictError("This letter is already used in the branch.", code="prefix_taken")
    service = Service(branch_id=branch_id, **data.model_dump())
    session.add(service)
    await session.flush()
    audit.record(
        session, "service_created", actor_user_id=actor.id, branch_id=branch_id, prefix=data.prefix
    )
    await _commit(session, "This letter is already used in the branch.", "prefix_taken")
    return service


async def update_service(
    session: AsyncSession, actor: User, service_id: int, data: ServiceUpdate
) -> Service:
    service = await get_service(session, service_id)
    values = data.model_dump(exclude_unset=True)
    for required in ("name_en", "name_ar", "prefix", "default_service_min", "is_active"):
        if values.get(required, ...) is None:
            values.pop(required)
    if "prefix" in values and await admin_repo.prefix_taken(
        session, service.branch_id, values["prefix"], service.id
    ):
        raise ConflictError("This letter is already used in the branch.", code="prefix_taken")
    opens = values.get("opens_at", service.opens_at)
    closes = values.get("closes_at", service.closes_at)
    if opens is not None and closes is not None and opens >= closes:
        raise ConflictError("Opening time must be before closing time.", code="invalid_hours")
    changed = _changes(service, values)
    if changed:
        audit.record(
            session,
            "service_updated",
            actor_user_id=actor.id,
            branch_id=service.branch_id,
            service_id=service.id,
            **changed,
        )
        await _commit(session, "This letter is already used in the branch.", "prefix_taken")
        await broker.publish(service.branch_id, [service.id], "service_updated")
    return service


# ---- Counters ----


async def get_counter(session: AsyncSession, counter_id: int) -> Counter:
    counter = await admin_repo.get_counter(session, counter_id)
    if counter is None:
        raise NotFoundError("This counter does not exist.", code="counter_not_found")
    return counter


async def _branch_services(
    session: AsyncSession, branch_id: int, service_ids: list[int]
) -> list[Service]:
    wanted = set(service_ids)
    services = await admin_repo.services_in_branch(session, branch_id, list(wanted))
    if len(services) != len(wanted):
        raise ConflictError(
            "Some services do not belong to this branch.", code="service_not_in_branch"
        )
    return services


async def create_counter(
    session: AsyncSession, actor: User, branch_id: int, data: CounterCreate
) -> Counter:
    await get_branch(session, branch_id)
    if await admin_repo.counter_name_taken(session, branch_id, data.name):
        raise ConflictError("A counter with this name exists.", code="counter_name_taken")
    services = await _branch_services(session, branch_id, data.service_ids)
    counter = Counter(branch_id=branch_id, name=data.name, services=services)
    session.add(counter)
    await session.flush()
    audit.record(
        session, "counter_created", actor_user_id=actor.id, branch_id=branch_id, counter=data.name
    )
    await _commit(session, "A counter with this name exists.", "counter_name_taken")
    return await get_counter(session, counter.id)


async def update_counter(
    session: AsyncSession, actor: User, counter_id: int, data: CounterUpdate
) -> Counter:
    counter = await get_counter(session, counter_id)
    changed: dict[str, Any] = {}
    if data.name is not None and data.name != counter.name:
        if await admin_repo.counter_name_taken(session, counter.branch_id, data.name, counter.id):
            raise ConflictError("A counter with this name exists.", code="counter_name_taken")
        changed["name"] = data.name
        counter.name = data.name
    if data.service_ids is not None:
        services = await _branch_services(session, counter.branch_id, data.service_ids)
        if {s.id for s in services} != {s.id for s in counter.services}:
            counter.services = services
            changed["services"] = sorted(s.prefix for s in services)
    if data.is_active is not None and data.is_active != counter.is_active:
        if not data.is_active and await admin_repo.open_sessions_for_counter(session, counter.id):
            raise ConflictError(
                "Someone is working at this counter. Ask them to stop first.",
                code="counter_in_use",
            )
        counter.is_active = data.is_active
        changed["is_active"] = str(data.is_active)
    if changed:
        audit.record(
            session,
            "counter_updated",
            actor_user_id=actor.id,
            branch_id=counter.branch_id,
            counter_id=counter.id,
            **changed,
        )
        await _commit(session, "A counter with this name exists.", "counter_name_taken")
        await broker.publish(counter.branch_id, [], "counter_updated")
    return await get_counter(session, counter.id)


# ---- Users ----


async def get_user(session: AsyncSession, user_id: int) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("This account does not exist.", code="user_not_found")
    return user


async def create_user(session: AsyncSession, actor: User, data: UserCreate) -> User:
    if data.branch_id is not None:
        await get_branch(session, data.branch_id)
    if await admin_repo.email_taken(session, data.email):
        raise ConflictError("An account with this email exists.", code="email_taken")
    user = User(
        email=data.email,
        full_name=data.full_name,
        role=data.role,
        branch_id=data.branch_id,
        password_hash=hash_password(data.password),
    )
    session.add(user)
    await session.flush()
    audit.record(
        session,
        "user_created",
        actor_user_id=actor.id,
        branch_id=data.branch_id,
        user_id=user.id,
        role=data.role.value,
    )
    await _commit(session, "An account with this email exists.", "email_taken")
    return user


async def update_user(session: AsyncSession, actor: User, user_id: int, data: UserUpdate) -> User:
    user = await get_user(session, user_id)
    values = data.model_dump(exclude_unset=True)
    password = values.pop("password", None)
    for required in ("full_name", "role", "is_active"):
        if values.get(required, ...) is None:
            values.pop(required)

    if user.id == actor.id and (
        values.get("is_active") is False or values.get("role", UserRole.ADMIN) != UserRole.ADMIN
    ):
        raise ConflictError(
            "You cannot deactivate or demote your own account.", code="cannot_change_self"
        )
    if values.get("branch_id") is not None:
        await get_branch(session, values["branch_id"])
    role = values.get("role", user.role)
    branch_id = values.get("branch_id", user.branch_id)
    if role == UserRole.STAFF and branch_id is None:
        raise ConflictError("Staff accounts need a branch.", code="branch_required")

    changed = _changes(user, values)
    if password is not None:
        user.password_hash = hash_password(password)
        changed["password_reset"] = True
    if values.get("is_active") is False or "branch_id" in changed:
        # A deactivated or moved account must not keep working at a counter.
        for staff_session in await admin_repo.open_sessions_for_user(session, user.id):
            staff_session.ended_at = utcnow()
    if changed:
        audit.record(
            session,
            "user_updated",
            actor_user_id=actor.id,
            branch_id=user.branch_id,
            user_id=user.id,
            **changed,
        )
        await session.commit()
    return user
