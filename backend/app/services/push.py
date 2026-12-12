"""Web Push alerts: "almost your turn" and "your turn", even with the page closed.

Alerts are sent by a local broker listener on the worker that made the change, never by the
pub/sub receivers, so each alert goes out once however many workers run. Sending happens after
the response, in the background, so a slow push service never slows a staff action.
"""

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, Protocol
from urllib.parse import urlsplit

from py_vapid import Vapid01
from pywebpush import WebPushException, webpush_async
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import ConflictError
from app.core.logging import get_logger
from app.db.models import PushSubscription, Ticket, TicketStatus
from app.realtime.events import NEAR_POSITION, BranchEvent
from app.repositories import tickets as tickets_repo
from app.schemas.push import PushSubscriptionIn
from app.services import ticket_actions
from app.services.queue import utcnow

logger = get_logger(__name__)

PUSH_TTL_SECONDS = 15 * 60
PUSH_TIMEOUT_SECONDS = 10
SUBSCRIBE_STATUSES = (TicketStatus.WAITING, TicketStatus.CALLED, TicketStatus.NO_SHOW)

MESSAGES: dict[str, dict[str, tuple[str, str]]] = {
    "near": {
        "en": (
            "Almost your turn",
            "Ticket {code}: you are number {position} in line. Head to the hall.",
        ),
        "ar": ("اقترب دورك", "التذكرة {code}: ترتيبك {position} في الطابور. توجّه إلى القاعة."),
    },
    "called": {
        "en": ("It's your turn", "Ticket {code}: please go to {counter}."),
        "ar": ("حان دورك", "التذكرة {code}: تفضّل إلى {counter}."),
    },
}


def endpoint_allowed(endpoint: str, allowed_hosts: list[str]) -> bool:
    """Only https endpoints of known push services, so clients cannot aim the server elsewhere."""
    parts = urlsplit(endpoint)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host or parts.port not in (None, 443):
        return False
    return any(host == allowed or host.endswith("." + allowed) for allowed in allowed_hosts)


def build_payload(
    kind: str, lang: str, ticket_id: int, code: str, **values: object
) -> dict[str, Any]:
    title, body = MESSAGES[kind].get(lang, MESSAGES[kind]["en"])
    return {
        "type": kind,
        "title": title,
        "body": body.format(code=code, **values),
        "url": f"/t/{ticket_id}",
        "tag": f"dawri-{ticket_id}",
    }


async def subscribe(
    session: AsyncSession,
    ticket_id: int,
    token: str | None,
    body: PushSubscriptionIn,
    settings: Settings | None = None,
) -> None:
    settings = settings or get_settings()
    if not settings.push_enabled:
        raise ConflictError(
            "Push notifications are not set up on this server.", code="push_disabled"
        )
    ticket = await ticket_actions.get_owned_ticket(session, ticket_id, token)
    if ticket.status not in SUBSCRIBE_STATUSES:
        raise ConflictError("This ticket is finished.", code="invalid_ticket_status")
    if not endpoint_allowed(body.endpoint, settings.push_allowed_hosts):
        raise ConflictError("This push service is not supported.", code="push_endpoint_not_allowed")
    values = {
        "ticket_id": ticket.id,
        "endpoint": body.endpoint,
        "p256dh": body.keys.p256dh,
        "auth": body.keys.auth,
        "lang": body.lang,
    }
    statement = insert(PushSubscription).values(**values)
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["ticket_id", "endpoint"],
            set_={"p256dh": body.keys.p256dh, "auth": body.keys.auth, "lang": body.lang},
        )
    )
    await session.commit()


async def unsubscribe(session: AsyncSession, ticket_id: int, token: str | None) -> None:
    ticket = await ticket_actions.get_owned_ticket(session, ticket_id, token)
    await session.execute(delete(PushSubscription).where(PushSubscription.ticket_id == ticket.id))
    await session.commit()


class PushSender(Protocol):
    async def send(self, subscription: PushSubscription, payload: dict[str, Any]) -> bool:
        """Deliver one notification. False means the subscription is gone and can be deleted."""
        ...


class WebPushSender:
    def __init__(self, settings: Settings) -> None:
        self._vapid = Vapid01.from_string(settings.vapid_private_key)
        self._subject = settings.vapid_subject

    async def send(self, subscription: PushSubscription, payload: dict[str, Any]) -> bool:
        try:
            await webpush_async(
                subscription_info={
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                },
                data=json.dumps(payload),
                vapid_private_key=self._vapid,
                vapid_claims={"sub": self._subject},  # a new dict: pywebpush adds aud and exp
                ttl=PUSH_TTL_SECONDS,
                timeout=PUSH_TIMEOUT_SECONDS,
            )
        except WebPushException as exc:
            if exc.status_code in (404, 410):
                return False
            logger.warning("push_failed", status=exc.status_code, ticket_id=subscription.ticket_id)
        except Exception as exc:  # noqa: BLE001 - a push problem must never break the queue
            logger.warning("push_failed", error=str(exc), ticket_id=subscription.ticket_id)
        return True


async def _deliver(
    session: AsyncSession,
    sender: PushSender,
    subscriptions: list[PushSubscription],
    make_payload: Callable[[PushSubscription], dict[str, Any]],
) -> int:
    sent = 0
    for subscription in subscriptions:
        if await sender.send(subscription, make_payload(subscription)):
            sent += 1
        else:
            await session.delete(subscription)
    return sent


async def notify(
    session: AsyncSession, event: BranchEvent, sender: PushSender, now: datetime | None = None
) -> int:
    """Send the alerts one queue change causes. Returns how many were sent."""
    now = now or utcnow()
    sent = 0

    called = event.called
    if called is not None:
        subs = list(
            await session.scalars(
                select(PushSubscription).where(PushSubscription.ticket_id == called.ticket_id)
            )
        )
        sent += await _deliver(
            session,
            sender,
            subs,
            lambda s: build_payload(
                "called", s.lang, called.ticket_id, called.code, counter=called.counter_name
            ),
        )

    if event.service_ids:
        rows = (
            await session.execute(
                select(PushSubscription, Ticket.code)
                .join(Ticket, Ticket.id == PushSubscription.ticket_id)
                .where(
                    Ticket.service_id.in_(event.service_ids),
                    Ticket.status == TicketStatus.WAITING,
                    PushSubscription.near_sent_at.is_(None),
                )
            )
        ).all()
        positions = await tickets_repo.waiting_positions(
            session, {sub.ticket_id for sub, _ in rows}
        )
        near = [
            (sub, code)
            for sub, code in rows
            if positions.get(sub.ticket_id, NEAR_POSITION + 1) <= NEAR_POSITION
        ]
        codes = {sub.id: code for sub, code in near}
        for sub, _ in near:
            sub.near_sent_at = now
        sent += await _deliver(
            session,
            sender,
            [sub for sub, _ in near],
            lambda s: build_payload(
                "near", s.lang, s.ticket_id, codes[s.id], position=positions[s.ticket_id]
            ),
        )

    await session.commit()
    return sent


def make_listener(
    session_factory: Callable[[], AsyncSession], sender: PushSender
) -> Callable[[BranchEvent], Any]:
    async def on_event(event: BranchEvent) -> None:
        if event.called is None and not event.service_ids:
            return
        try:
            async with session_factory() as session:
                await notify(session, event, sender)
        except Exception as exc:  # noqa: BLE001
            logger.warning("push_notify_failed", branch_id=event.branch_id, error=str(exc))

    return on_event
