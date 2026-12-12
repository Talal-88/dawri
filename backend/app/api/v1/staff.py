"""Staff endpoints: work at a counter and serve customers."""

from datetime import timedelta

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentStaffSession, SessionDep, StaffUser
from app.core.errors import ConflictError, NotFoundError
from app.db.models import Branch, StaffSession, Ticket, UserRole
from app.repositories import branches as branches_repo
from app.repositories import tickets as tickets_repo
from app.schemas.errors import ErrorResponse, ResponsesDoc
from app.schemas.queue import (
    BranchPublic,
    CallNextResponse,
    CounterOption,
    ServiceBrief,
    StaffBranch,
    StaffQueue,
    StaffSessionCreate,
    StaffSessionRead,
    StaffTicket,
    TransferRequest,
)
from app.services import queue, staff_sessions, ticket_actions

router = APIRouter(prefix="/staff", tags=["staff"])

ERRORS: ResponsesDoc = {
    401: {"model": ErrorResponse, "description": "Not logged in"},
    403: {"model": ErrorResponse, "description": "Not staff"},
    404: {"model": ErrorResponse, "description": "Not found"},
    409: {"model": ErrorResponse, "description": "No counter chosen, or invalid ticket status"},
}


def session_read(staff_session: StaffSession) -> StaffSessionRead:
    return StaffSessionRead(
        id=staff_session.id,
        counter_id=staff_session.counter_id,
        counter_name=staff_session.counter.name,
        services=[ServiceBrief.model_validate(s) for s in staff_session.counter.services],
        started_at=staff_session.started_at,
    )


def staff_ticket(ticket: Ticket) -> StaffTicket:
    return StaffTicket.model_validate(ticket)


@router.get("/branch", response_model=StaffBranch, responses=ERRORS)
async def staff_branch(
    session: SessionDep,
    user: StaffUser,
    branch_id: int | None = Query(default=None, description="Admins only: which branch"),
) -> StaffBranch:
    """The branch's services and counters, with who works where."""
    target = branch_id if user.role == UserRole.ADMIN and branch_id else user.branch_id
    if target is None:
        raise ConflictError("Choose a branch first.", code="branch_required")
    branch = await branches_repo.get_with_services(session, target)
    if branch is None:
        raise NotFoundError("This branch does not exist.", code="branch_not_found")
    counters = await branches_repo.list_counters(session, branch.id)
    open_sessions = await branches_repo.open_sessions_by_counter(session, branch.id)
    return StaffBranch(
        branch=BranchPublic.model_validate(branch),
        services=[ServiceBrief.model_validate(s) for s in branch.services if s.is_active],
        counters=[
            CounterOption(
                id=counter.id,
                name=counter.name,
                services=[ServiceBrief.model_validate(s) for s in counter.services],
                busy=counter.id in open_sessions,
                occupied_by=(
                    open_sessions[counter.id].user.full_name
                    if counter.id in open_sessions
                    else None
                ),
                mine=counter.id in open_sessions and open_sessions[counter.id].user_id == user.id,
            )
            for counter in counters
        ],
    )


@router.post(
    "/sessions",
    response_model=StaffSessionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Start working at a counter",
    responses=ERRORS,
)
async def start_session(
    body: StaffSessionCreate, session: SessionDep, user: StaffUser
) -> StaffSessionRead:
    staff_session = await staff_sessions.start(session, user, body.counter_id)
    return session_read(staff_session)


@router.get("/sessions/current", response_model=StaffSessionRead, responses=ERRORS)
async def current_session(staff_session: CurrentStaffSession) -> StaffSessionRead:
    return session_read(staff_session)


@router.delete(
    "/sessions/current",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Stop working at the counter",
    responses=ERRORS,
)
async def end_session(session: SessionDep, user: StaffUser) -> Response:
    await staff_sessions.end(session, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/queue", response_model=StaffQueue, responses=ERRORS)
async def staff_queue(session: SessionDep, staff_session: CurrentStaffSession) -> StaffQueue:
    counter = staff_session.counter
    branch = await session.get(Branch, counter.branch_id)
    assert branch is not None  # noqa: S101 - enforced by foreign keys
    branch_day = queue.service_day(branch, queue.utcnow())
    waiting = await tickets_repo.list_waiting(
        session, [s.id for s in counter.services if s.is_active], branch_day
    )
    current = await tickets_repo.current_for_counter(session, counter.id)
    since = queue.utcnow() - timedelta(minutes=branch.no_show_hold_min)
    missed = await tickets_repo.list_missed(session, counter.id, since)
    return StaffQueue(
        session=session_read(staff_session),
        current=staff_ticket(current) if current else None,
        waiting=[staff_ticket(t) for t in waiting],
        missed=[staff_ticket(t) for t in missed],
        no_show_hold_min=branch.no_show_hold_min,
    )


@router.post("/call-next", response_model=CallNextResponse, responses=ERRORS)
async def call_next(
    session: SessionDep, user: StaffUser, staff_session: CurrentStaffSession
) -> CallNextResponse:
    ticket = await queue.call_next(session, user, staff_session)
    return CallNextResponse(ticket=staff_ticket(ticket) if ticket else None)


@router.post("/tickets/{ticket_id}/recall", response_model=StaffTicket, responses=ERRORS)
async def recall(
    ticket_id: int, session: SessionDep, staff_session: CurrentStaffSession
) -> StaffTicket:
    return staff_ticket(await ticket_actions.recall(session, staff_session, ticket_id))


@router.post("/tickets/{ticket_id}/serve", response_model=StaffTicket, responses=ERRORS)
async def serve(
    ticket_id: int, session: SessionDep, staff_session: CurrentStaffSession
) -> StaffTicket:
    return staff_ticket(await ticket_actions.serve(session, staff_session, ticket_id))


@router.post("/tickets/{ticket_id}/complete", response_model=StaffTicket, responses=ERRORS)
async def complete(
    ticket_id: int, session: SessionDep, staff_session: CurrentStaffSession
) -> StaffTicket:
    return staff_ticket(await ticket_actions.complete(session, staff_session, ticket_id))


@router.post("/tickets/{ticket_id}/no-show", response_model=StaffTicket, responses=ERRORS)
async def no_show(
    ticket_id: int, session: SessionDep, staff_session: CurrentStaffSession
) -> StaffTicket:
    return staff_ticket(await ticket_actions.no_show(session, staff_session, ticket_id))


@router.post(
    "/tickets/{ticket_id}/transfer",
    response_model=StaffTicket,
    summary="Move the ticket to another service (returns the new ticket)",
    responses=ERRORS,
)
async def transfer(
    ticket_id: int,
    body: TransferRequest,
    session: SessionDep,
    staff_session: CurrentStaffSession,
) -> StaffTicket:
    new_ticket = await ticket_actions.transfer(session, staff_session, ticket_id, body.service_id)
    return staff_ticket(new_ticket)
