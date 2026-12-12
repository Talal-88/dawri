"""Queue engine: joining, ticket views and calling the next customer.

Every public function here runs its whole change in one transaction and commits at the end, so
a route handler only has to call one function.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.security import generate_ticket_token, hash_ticket_token
from app.db.models import Branch, BranchStatus, Service, StaffSession, Ticket, TicketStatus, User
from app.realtime import broker
from app.realtime.events import CalledInfo
from app.repositories import branches as branches_repo
from app.repositories import tickets as tickets_repo
from app.schemas.queue import ServicePublic, TicketPublic
from app.services import audit
from app.services.eta import (
    MAX_SAMPLE_MINUTES,
    RECENT_DAYS,
    RECENT_SAMPLES,
    blended_minutes,
    estimate_wait_minutes,
)


def utcnow() -> datetime:
    return datetime.now(UTC)


def service_day(branch: Branch, now: datetime) -> date:
    """The calendar day in the branch's own time zone. Ticket numbers restart on this day."""
    return now.astimezone(ZoneInfo(branch.timezone)).date()


def local_time(branch: Branch, now: datetime) -> time:
    return now.astimezone(ZoneInfo(branch.timezone)).time()


def is_service_open(branch: Branch, service: Service, now: datetime) -> bool:
    if branch.status != BranchStatus.OPEN or not service.is_active:
        return False
    current = local_time(branch, now)
    if service.opens_at is not None and current < service.opens_at:
        return False
    return not (service.closes_at is not None and current >= service.closes_at)


def ticket_code(prefix: str, number: int) -> str:
    return f"{prefix}-{number:03d}"


async def minutes_per_customer(
    session: AsyncSession, services: Sequence[Service], now: datetime
) -> dict[int, float]:
    """Expected minutes per customer of each service, learned from recent service times."""
    recent = await tickets_repo.recent_service_minutes(
        session,
        [s.id for s in services],
        now - timedelta(days=RECENT_DAYS),
        RECENT_SAMPLES,
        MAX_SAMPLE_MINUTES,
    )
    return {
        s.id: blended_minutes(s.default_service_min, *recent.get(s.id, (0.0, 0))) for s in services
    }


async def get_branch(session: AsyncSession, slug: str) -> Branch:
    branch = await branches_repo.get_by_slug(session, slug)
    if branch is None:
        raise NotFoundError(f"Branch '{slug}' does not exist.", code="branch_not_found")
    return branch


async def list_services(
    session: AsyncSession, slug: str, now: datetime | None = None
) -> list[ServicePublic]:
    now = now or utcnow()
    branch = await get_branch(session, slug)
    day = service_day(branch, now)
    active = [s for s in branch.services if s.is_active]
    minutes = await minutes_per_customer(session, active, now)
    result = []
    for service in active:
        waiting = await tickets_repo.count_waiting(session, service.id, day)
        counters = await tickets_repo.count_open_counters(session, service.id)
        result.append(
            ServicePublic(
                id=service.id,
                name_en=service.name_en,
                name_ar=service.name_ar,
                prefix=service.prefix,
                is_open=is_service_open(branch, service, now),
                waiting_count=waiting,
                estimated_wait_min=estimate_wait_minutes(waiting, minutes[service.id], counters),
            )
        )
    return result


@dataclass(frozen=True)
class JoinResult:
    ticket: Ticket
    token: str


async def join(
    session: AsyncSession,
    slug: str,
    service_id: int,
    device_token: str | None,
    now: datetime | None = None,
) -> JoinResult:
    """Give the customer a new ticket for a service.

    A device that already holds an active ticket in this branch gets 409 with that ticket's id.
    A device that sends its previous token keeps it, so it stays the same device.
    """
    now = now or utcnow()
    branch = await get_branch(session, slug)
    service = next((s for s in branch.services if s.id == service_id), None)
    if service is None:
        raise NotFoundError("This service does not exist in this branch.", code="service_not_found")
    if branch.status != BranchStatus.OPEN:
        raise AppError("This branch is not taking new tickets now.", code="branch_not_open")
    if not is_service_open(branch, service, now):
        raise AppError("This service is closed now.", code="service_closed")

    token = device_token or generate_ticket_token()
    token_hash = hash_ticket_token(token)
    existing = await tickets_repo.find_active_by_device(session, branch.id, token_hash)
    if existing is not None:
        raise ConflictError(
            "You already have an active ticket in this branch.",
            code="active_ticket_exists",
            details={"ticket_id": existing.id},
        )

    day = service_day(branch, now)
    number = await tickets_repo.next_ticket_number(session, service.id, day)
    ticket = Ticket(
        branch_id=branch.id,
        service_id=service.id,
        number=number,
        code=ticket_code(service.prefix, number),
        service_day=day,
        status=TicketStatus.WAITING,
        device_token_hash=token_hash,
        priority_at=now,
    )
    session.add(ticket)
    try:
        await session.commit()
    except IntegrityError as exc:
        # Two joins from the same device at the same moment: the partial unique index wins.
        await session.rollback()
        raise ConflictError(
            "You already have an active ticket in this branch.", code="active_ticket_exists"
        ) from exc
    await broker.publish(branch.id, [service.id], "join")
    return JoinResult(ticket=ticket, token=token)


async def ticket_view(session: AsyncSession, ticket: Ticket) -> TicketPublic:
    """The customer's view of one ticket: position, estimated wait and now serving."""
    return (await ticket_views(session, [ticket]))[ticket.id]


async def ticket_views(session: AsyncSession, tickets: Sequence[Ticket]) -> dict[int, TicketPublic]:
    """Build the customer view of many tickets with a fixed number of queries.

    Used to push updates to every connected customer after a queue change, so the cost does
    not grow with one query per customer.
    """
    if not tickets:
        return {}
    service_ids = {t.service_id for t in tickets}
    days = {t.service_day for t in tickets}

    services = await tickets_repo.services_by_id(session, service_ids)
    minutes = await minutes_per_customer(session, list(services.values()), utcnow())
    branch_slugs = await tickets_repo.branch_slugs(session, {t.branch_id for t in tickets})
    positions = await tickets_repo.waiting_positions(
        session, [t.id for t in tickets if t.status == TicketStatus.WAITING]
    )
    open_counters = await tickets_repo.open_counters_by_service(session, service_ids)
    now_serving = await tickets_repo.now_serving(session, service_ids, days)
    counter_names = await tickets_repo.counter_names(
        session, {t.counter_id for t in tickets if t.counter_id is not None}
    )
    successors = await tickets_repo.transfer_successors(
        session, [t.id for t in tickets if t.status == TicketStatus.TRANSFERRED]
    )

    views = {}
    for ticket in tickets:
        service = services[ticket.service_id]
        position = positions.get(ticket.id)
        people_ahead = position - 1 if position is not None else None
        eta = (
            estimate_wait_minutes(
                people_ahead, minutes[service.id], open_counters.get(service.id, 0)
            )
            if people_ahead is not None
            else None
        )
        views[ticket.id] = TicketPublic(
            id=ticket.id,
            code=ticket.code,
            status=ticket.status,
            branch_slug=branch_slugs[ticket.branch_id],
            service_id=service.id,
            service_name_en=service.name_en,
            service_name_ar=service.name_ar,
            position=position,
            people_ahead=people_ahead,
            estimated_wait_min=eta,
            now_serving=now_serving.get((service.id, ticket.service_day)),
            counter_name=counter_names.get(ticket.counter_id) if ticket.counter_id else None,
            more_time_used=ticket.more_time_used,
            next_ticket_id=successors.get(ticket.id),
            created_at=ticket.created_at,
            called_at=ticket.called_at,
        )
    return views


async def call_next(
    session: AsyncSession, user: User, staff_session: StaffSession, now: datetime | None = None
) -> Ticket | None:
    """Call the next customer to this staff member's counter.

    A ticket still being served at the counter is completed first. A ticket that was called
    but not yet served must be served or marked as a no-show before calling the next one.
    """
    now = now or utcnow()
    counter = staff_session.counter
    branch = await session.get(Branch, counter.branch_id)
    assert branch is not None  # noqa: S101 - enforced by foreign keys
    if branch.status == BranchStatus.CLOSED:
        raise AppError("The branch is closed.", code="branch_closed")

    current = await tickets_repo.current_for_counter(session, counter.id)
    if current is not None and current.status == TicketStatus.CALLED:
        raise ConflictError(
            f"Ticket {current.code} was called but not served yet. Serve it or mark it as a "
            "no-show first.",
            code="ticket_still_called",
            details={"ticket_id": current.id},
        )
    if current is not None:
        current.status = TicketStatus.SERVED
        current.finished_at = now
        audit.record(
            session, "complete", actor_user_id=user.id, branch_id=branch.id, ticket=current
        )

    await tickets_repo.expire_no_shows(session, branch.id, now, branch.no_show_hold_min)

    service_ids = [s.id for s in counter.services if s.is_active]
    ticket = await tickets_repo.lock_next_waiting(session, service_ids, service_day(branch, now))
    if ticket is not None:
        ticket.status = TicketStatus.CALLED
        ticket.counter_id = counter.id
        ticket.called_by = user.id
        ticket.called_at = now
        audit.record(
            session,
            "call_next",
            actor_user_id=user.id,
            branch_id=branch.id,
            ticket=ticket,
            counter=counter.name,
        )
    await session.commit()

    changed = {t.service_id for t in (current, ticket) if t is not None}
    if changed:
        called = (
            CalledInfo(
                ticket_id=ticket.id,
                code=ticket.code,
                counter_name=counter.name,
                service_id=ticket.service_id,
            )
            if ticket is not None
            else None
        )
        await broker.publish(branch.id, changed, "call_next", called)
    return ticket
