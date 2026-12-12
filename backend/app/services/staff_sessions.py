"""Staff working sessions: which counter a staff member is serving at."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.db.models import StaffSession, User, UserRole
from app.realtime import broker
from app.repositories import branches as branches_repo
from app.services import audit
from app.services.queue import utcnow


async def start(session: AsyncSession, user: User, counter_id: int) -> StaffSession:
    counter = await branches_repo.get_counter_with_services(session, counter_id)
    if counter is None or not counter.is_active:
        raise NotFoundError("This counter does not exist.", code="counter_not_found")
    if user.role != UserRole.ADMIN and user.branch_id != counter.branch_id:
        raise ForbiddenError("This counter belongs to another branch.")

    occupied = await branches_repo.get_open_session_for_counter(session, counter.id)
    if occupied is not None and occupied.user_id != user.id:
        raise ConflictError("Someone else is working at this counter.", code="counter_busy")

    current = await branches_repo.get_open_staff_session(session, user.id)
    if current is not None:
        if current.counter_id == counter.id:
            return current
        current.ended_at = utcnow()
        await session.flush()

    staff_session = StaffSession(user_id=user.id, counter_id=counter.id, counter=counter)
    session.add(staff_session)
    audit.record(
        session,
        "session_start",
        actor_user_id=user.id,
        branch_id=counter.branch_id,
        counter=counter.name,
    )
    await session.commit()
    # Open counters change the estimated wait of every customer of these services.
    await broker.publish(counter.branch_id, [s.id for s in counter.services], "counter_opened")
    return staff_session


async def require_open(session: AsyncSession, user: User) -> StaffSession:
    staff_session = await branches_repo.get_open_staff_session(session, user.id)
    if staff_session is None:
        raise ConflictError("Choose a counter first.", code="no_active_session")
    return staff_session


async def end(session: AsyncSession, user: User) -> None:
    staff_session = await require_open(session, user)
    staff_session.ended_at = utcnow()
    audit.record(
        session,
        "session_end",
        actor_user_id=user.id,
        branch_id=staff_session.counter.branch_id,
        counter=staff_session.counter.name,
    )
    await session.commit()
    await broker.publish(
        staff_session.counter.branch_id,
        [s.id for s in staff_session.counter.services],
        "counter_closed",
    )
