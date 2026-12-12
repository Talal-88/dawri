"""Web Push: the server's public key and a ticket's push subscription."""

from fastapi import APIRouter, status

from app.api.deps import SessionDep, TicketToken
from app.core.config import get_settings
from app.schemas.errors import ErrorResponse, ResponsesDoc
from app.schemas.push import PushConfig, PushSubscriptionIn
from app.services import push

router = APIRouter(tags=["push"])

ERRORS: ResponsesDoc = {
    401: {"model": ErrorResponse, "description": "Missing ticket token"},
    403: {"model": ErrorResponse, "description": "Not this device's ticket"},
    404: {"model": ErrorResponse, "description": "Ticket not found"},
    409: {
        "model": ErrorResponse,
        "description": "Push is off, ticket finished or endpoint refused",
    },
}


@router.get("/push/config", response_model=PushConfig)
async def push_config() -> PushConfig:
    settings = get_settings()
    return PushConfig(
        enabled=settings.push_enabled,
        public_key=settings.vapid_public_key if settings.push_enabled else None,
    )


@router.put(
    "/tickets/{ticket_id}/push",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Get alerts for this ticket as push notifications",
    responses=ERRORS,
)
async def subscribe(
    ticket_id: int, body: PushSubscriptionIn, session: SessionDep, token: TicketToken = None
) -> None:
    await push.subscribe(session, ticket_id, token, body)


@router.delete(
    "/tickets/{ticket_id}/push",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Stop push notifications for this ticket",
    responses=ERRORS,
)
async def unsubscribe(ticket_id: int, session: SessionDep, token: TicketToken = None) -> None:
    await push.unsubscribe(session, ticket_id, token)
