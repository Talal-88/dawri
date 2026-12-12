"""Customer endpoints: no account, ownership proven by the ticket token."""

from fastapi import APIRouter, Depends, status

from app.api.deps import SessionDep, TicketToken, limit_joins
from app.realtime.manager import manager
from app.schemas.errors import ErrorResponse, ResponsesDoc
from app.schemas.queue import (
    BranchPublic,
    DisplaySnapshot,
    JoinRequest,
    JoinResponse,
    ServicePublic,
    TicketPublic,
)
from app.services import queue, ticket_actions

router = APIRouter(tags=["customers"])

NOT_FOUND: ResponsesDoc = {404: {"model": ErrorResponse, "description": "Not found"}}
TOKEN_ERRORS: ResponsesDoc = {
    401: {"model": ErrorResponse, "description": "Missing or wrong ticket token"},
    404: {"model": ErrorResponse, "description": "Ticket not found"},
    409: {"model": ErrorResponse, "description": "Not allowed in the ticket's current status"},
}


@router.get("/branches/{slug}", response_model=BranchPublic, responses=NOT_FOUND)
async def get_branch(slug: str, session: SessionDep) -> BranchPublic:
    return BranchPublic.model_validate(await queue.get_branch(session, slug))


@router.get("/branches/{slug}/services", response_model=list[ServicePublic], responses=NOT_FOUND)
async def list_services(slug: str, session: SessionDep) -> list[ServicePublic]:
    return await queue.list_services(session, slug)


@router.get(
    "/branches/{slug}/display",
    response_model=DisplaySnapshot,
    summary="Tickets being called now (for the hall display)",
    responses=NOT_FOUND,
)
async def display(slug: str, session: SessionDep) -> DisplaySnapshot:
    branch = await queue.get_branch(session, slug)
    return await manager.display_snapshot(branch.id)


@router.post(
    "/branches/{slug}/tickets",
    response_model=JoinResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Join a queue",
    dependencies=[Depends(limit_joins)],
    responses={
        400: {"model": ErrorResponse, "description": "Branch or service not taking tickets"},
        404: {"model": ErrorResponse, "description": "Branch or service not found"},
        409: {"model": ErrorResponse, "description": "This device already has an active ticket"},
        429: {"model": ErrorResponse, "description": "Too many joins from this address"},
    },
)
async def join_queue(
    slug: str,
    body: JoinRequest,
    session: SessionDep,
    device_token: TicketToken = None,
) -> JoinResponse:
    result = await queue.join(session, slug, body.service_id, device_token)
    return JoinResponse(ticket=await queue.ticket_view(session, result.ticket), token=result.token)


@router.get("/tickets/{ticket_id}", response_model=TicketPublic, responses=TOKEN_ERRORS)
async def get_ticket(
    ticket_id: int, session: SessionDep, token: TicketToken = None
) -> TicketPublic:
    ticket = await ticket_actions.get_owned_ticket(session, ticket_id, token)
    return await queue.ticket_view(session, ticket)


@router.post(
    "/tickets/{ticket_id}/more-time",
    response_model=TicketPublic,
    summary="Move back a few positions (once)",
    responses=TOKEN_ERRORS,
)
async def more_time(ticket_id: int, session: SessionDep, token: TicketToken = None) -> TicketPublic:
    ticket = await ticket_actions.more_time(session, ticket_id, token)
    return await queue.ticket_view(session, ticket)


@router.delete(
    "/tickets/{ticket_id}",
    response_model=TicketPublic,
    summary="Leave the queue",
    responses=TOKEN_ERRORS,
)
async def leave_queue(
    ticket_id: int, session: SessionDep, token: TicketToken = None
) -> TicketPublic:
    ticket = await ticket_actions.leave(session, ticket_id, token)
    return await queue.ticket_view(session, ticket)
