"""Web Push: endpoint checks, subscriptions, near and called alerts, once per change."""

import asyncio
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.models import PushSubscription, Ticket, TicketStatus
from app.realtime import broker
from app.realtime.events import BranchEvent, CalledInfo
from app.services import push
from tests.factories import make_branch, make_service, make_ticket

ALLOWED = get_settings().push_allowed_hosts
FCM = "https://fcm.googleapis.com/fcm/send/abc123"


@pytest.mark.parametrize(
    ("endpoint", "allowed"),
    [
        (FCM, True),
        ("https://updates.push.services.mozilla.com/wpush/v2/x", True),
        ("https://db5p.notify.windows.com/w/?token=x", True),
        ("https://web.push.apple.com/QGx", True),
        ("http://fcm.googleapis.com/fcm/send/x", False),  # not https
        ("https://fcm.googleapis.com:8443/x", False),  # other port
        ("https://169.254.169.254/latest/meta-data", False),  # cloud metadata address
        ("https://localhost/x", False),
        ("https://fcm.googleapis.com.evil.example/x", False),  # look-alike host
        ("https://evilfcm.googleapis.com.example/x", False),
        ("not a url", False),
    ],
)
def test_only_known_push_services_are_allowed(endpoint: str, allowed: bool) -> None:
    assert push.endpoint_allowed(endpoint, ALLOWED) is allowed


def test_payloads_follow_the_customer_language() -> None:
    english = push.build_payload("called", "en", 7, "A-007", counter="Counter 2")
    arabic = push.build_payload("near", "ar", 7, "A-007", position=2)

    assert english == {
        "type": "called",
        "title": "It's your turn",
        "body": "Ticket A-007: please go to Counter 2.",
        "url": "/t/7",
        "tag": "dawri-7",
    }
    assert arabic["title"] == "اقترب دورك"
    assert "A-007" in arabic["body"]
    assert "2" in arabic["body"]


async def test_local_listeners_run_once_in_the_background() -> None:
    seen: list[str] = []

    async def listener(event: BranchEvent) -> None:
        await asyncio.sleep(0)
        seen.append(event.reason)

    async def broken(_: BranchEvent) -> None:
        raise RuntimeError("boom")

    broker.add_local_listener(listener)
    broker.add_local_listener(broken)
    try:
        await broker.publish(1, [2], "call_next")
        await broker.drain_local_listeners()
    finally:
        broker.remove_local_listener(listener)
        broker.remove_local_listener(broken)

    assert seen == ["call_next"]


async def test_push_config_when_push_is_off(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    off = get_settings().model_copy(update={"vapid_public_key": "", "vapid_private_key": ""})
    monkeypatch.setattr("app.api.v1.push.get_settings", lambda: off)

    response = await client.get("/api/v1/push/config")

    assert response.json() == {"enabled": False, "public_key": None}


class FakeSender:
    def __init__(self, gone: set[str] | None = None) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.gone = gone or set()

    async def send(self, subscription: PushSubscription, payload: dict[str, Any]) -> bool:
        if subscription.endpoint in self.gone:
            return False
        self.sent.append((subscription.endpoint, payload))
        return True


@pytest.fixture
def push_on(monkeypatch: pytest.MonkeyPatch) -> Settings:
    settings = get_settings().model_copy(
        update={"vapid_public_key": "test-public", "vapid_private_key": "test-private"}
    )
    monkeypatch.setattr(push, "get_settings", lambda: settings)
    monkeypatch.setattr("app.api.v1.push.get_settings", lambda: settings)
    return settings


def subscription_body(endpoint: str = FCM, lang: str = "en") -> dict[str, Any]:
    return {"endpoint": endpoint, "keys": {"p256dh": "p" * 20, "auth": "a" * 10}, "lang": lang}


@pytest.mark.integration
async def test_subscribe_needs_push_to_be_set_up(
    api_client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    off = get_settings().model_copy(update={"vapid_public_key": "", "vapid_private_key": ""})
    monkeypatch.setattr(push, "get_settings", lambda: off)
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    joined = await api_client.post(
        f"/api/v1/branches/{branch.slug}/tickets", json={"service_id": service.id}
    )
    ticket_id, token = joined.json()["ticket"]["id"], joined.json()["token"]

    response = await api_client.put(
        f"/api/v1/tickets/{ticket_id}/push",
        json=subscription_body(),
        headers={"X-Ticket-Token": token},
    )

    assert response.json()["error"]["code"] == "push_disabled"


@pytest.mark.integration
async def test_subscribe_and_unsubscribe(
    api_client: AsyncClient, db_session: AsyncSession, push_on: Settings
) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    joined = await api_client.post(
        f"/api/v1/branches/{branch.slug}/tickets", json={"service_id": service.id}
    )
    ticket_id, token = joined.json()["ticket"]["id"], joined.json()["token"]
    url = f"/api/v1/tickets/{ticket_id}/push"
    headers = {"X-Ticket-Token": token}

    config = await api_client.get("/api/v1/push/config")
    first = await api_client.put(url, json=subscription_body(), headers=headers)
    again = await api_client.put(url, json=subscription_body(lang="ar"), headers=headers)
    metadata = await api_client.put(
        url, json=subscription_body("https://169.254.169.254/latest"), headers=headers
    )
    stranger = await api_client.put(
        url, json=subscription_body(), headers={"X-Ticket-Token": "x" * 43}
    )

    assert config.json() == {"enabled": True, "public_key": "test-public"}
    assert first.status_code == 204
    assert again.status_code == 204
    assert metadata.json()["error"]["code"] == "push_endpoint_not_allowed"
    assert stranger.json()["error"]["code"] == "invalid_ticket_token"
    rows = list(await db_session.scalars(select(PushSubscription)))
    assert [(r.ticket_id, r.lang) for r in rows] == [(ticket_id, "ar")]

    removed = await api_client.delete(url, headers=headers)

    assert removed.status_code == 204
    count = await db_session.scalar(select(func.count()).select_from(PushSubscription))
    assert count == 0


@pytest.mark.integration
async def test_near_and_called_alerts_are_sent_once(db_session: AsyncSession) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    tickets: list[Ticket] = []
    for number in range(1, 6):
        ticket = await make_ticket(db_session, service, number, status=TicketStatus.WAITING)
        tickets.append(ticket)
        db_session.add(
            PushSubscription(
                ticket_id=ticket.id,
                endpoint=f"{FCM}/{number}",
                p256dh="p",
                auth="a",
                lang="ar" if number == 3 else "en",
            )
        )
    await db_session.flush()
    change = BranchEvent(branch_id=branch.id, service_ids=[service.id], reason="join")
    sender = FakeSender(gone={f"{FCM}/2"})

    first = await push.notify(db_session, change, sender)
    repeat = await push.notify(db_session, change, sender)

    # Positions 1 to 3 are near; the second one's browser unsubscribed, so it is deleted.
    assert first == 2
    assert repeat == 0
    assert [(endpoint, p["type"]) for endpoint, p in sender.sent] == [
        (f"{FCM}/1", "near"),
        (f"{FCM}/3", "near"),
    ]
    assert sender.sent[1][1]["title"] == "اقترب دورك"
    remaining = await db_session.scalars(select(PushSubscription.endpoint))
    assert f"{FCM}/2" not in set(remaining)

    # Ticket 1 is called: it gets "your turn" and ticket 4 moves up to position 3.
    tickets[0].status = TicketStatus.CALLED
    await db_session.flush()
    sender.sent.clear()
    called = BranchEvent(
        branch_id=branch.id,
        service_ids=[service.id],
        reason="call_next",
        called=CalledInfo(
            ticket_id=tickets[0].id, code="A-001", counter_name="Counter 1", service_id=service.id
        ),
    )

    sent = await push.notify(db_session, called, sender)

    assert sent == 2
    assert sender.sent[0] == (
        f"{FCM}/1",
        push.build_payload("called", "en", tickets[0].id, "A-001", counter="Counter 1"),
    )
    assert sender.sent[1][0] == f"{FCM}/4"
    assert sender.sent[1][1]["body"] == "Ticket A-004: you are number 3 in line. Head to the hall."
