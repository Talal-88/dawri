"""End-to-end queue flow through the HTTP API: a customer joins, staff serve them."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.db.models import Branch, Counter, Service, User, UserRole
from tests.factories import make_branch, make_counter, make_service, make_user

pytestmark = pytest.mark.integration


class World:
    branch: Branch
    general: Service
    accounts: Service
    counter: Counter
    staff: User
    headers: dict[str, str]


@pytest.fixture
async def w(db_session: AsyncSession) -> World:
    world = World()
    world.branch = await make_branch(db_session, slug="muscat-main")
    world.general = await make_service(db_session, world.branch, prefix="A")
    world.accounts = await make_service(db_session, world.branch, prefix="B")
    world.counter = await make_counter(
        db_session, world.branch, [world.general, world.accounts], name="Counter 1"
    )
    world.staff = await make_user(db_session, branch_id=world.branch.id, role=UserRole.STAFF)
    token, _ = create_access_token(world.staff.id, "staff")
    world.headers = {"Authorization": f"Bearer {token}"}
    return world


async def customer_joins(client: AsyncClient, w: World, service: Service) -> tuple[int, str]:
    response = await client.post(
        f"/api/v1/branches/{w.branch.slug}/tickets", json={"service_id": service.id}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return body["ticket"]["id"], body["token"]


async def start_counter(client: AsyncClient, w: World) -> None:
    response = await client.post(
        "/api/v1/staff/sessions", json={"counter_id": w.counter.id}, headers=w.headers
    )
    assert response.status_code == 201, response.text


async def test_branch_and_services_are_public(api_client: AsyncClient, w: World) -> None:
    branch = await api_client.get("/api/v1/branches/muscat-main")
    services = await api_client.get("/api/v1/branches/muscat-main/services")
    missing = await api_client.get("/api/v1/branches/nowhere")

    assert branch.status_code == 200
    assert branch.json()["status"] == "open"
    assert [s["prefix"] for s in services.json()] == ["A", "B"]
    assert services.json()[0]["is_open"] is True
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "branch_not_found"


async def test_customer_and_staff_flow(api_client: AsyncClient, w: World) -> None:
    ticket_id, token = await customer_joins(api_client, w, w.general)
    customer = {"X-Ticket-Token": token}

    ticket = (await api_client.get(f"/api/v1/tickets/{ticket_id}", headers=customer)).json()
    assert ticket["code"] == "A-001"
    assert ticket["status"] == "waiting"
    assert ticket["position"] == 1

    await start_counter(api_client, w)
    queue_view = (await api_client.get("/api/v1/staff/queue", headers=w.headers)).json()
    assert [t["code"] for t in queue_view["waiting"]] == ["A-001"]
    assert queue_view["session"]["counter_name"] == "Counter 1"

    called = (await api_client.post("/api/v1/staff/call-next", headers=w.headers)).json()
    assert called["ticket"]["id"] == ticket_id

    ticket = (await api_client.get(f"/api/v1/tickets/{ticket_id}", headers=customer)).json()
    assert ticket["status"] == "called"
    assert ticket["counter_name"] == "Counter 1"
    assert ticket["now_serving"] == "A-001"

    for action, status in [("recall", "called"), ("serve", "serving"), ("complete", "served")]:
        response = await api_client.post(
            f"/api/v1/staff/tickets/{ticket_id}/{action}", headers=w.headers
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status

    empty = await api_client.post("/api/v1/staff/call-next", headers=w.headers)
    assert empty.json() == {"ticket": None}


async def test_ticket_needs_its_token(api_client: AsyncClient, w: World) -> None:
    ticket_id, _ = await customer_joins(api_client, w, w.general)

    no_token = await api_client.get(f"/api/v1/tickets/{ticket_id}")
    wrong = await api_client.get(f"/api/v1/tickets/{ticket_id}", headers={"X-Ticket-Token": "nope"})

    assert no_token.status_code == 401
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "invalid_ticket_token"


async def test_same_device_cannot_take_two_tickets(api_client: AsyncClient, w: World) -> None:
    ticket_id, token = await customer_joins(api_client, w, w.general)

    response = await api_client.post(
        f"/api/v1/branches/{w.branch.slug}/tickets",
        json={"service_id": w.accounts.id},
        headers={"X-Ticket-Token": token},
    )

    assert response.status_code == 409
    assert response.json()["error"]["details"] == {"ticket_id": ticket_id}


async def test_leave_and_more_time(api_client: AsyncClient, w: World) -> None:
    first_id, first_token = await customer_joins(api_client, w, w.general)
    for _ in range(3):
        await customer_joins(api_client, w, w.general)

    moved = await api_client.post(
        f"/api/v1/tickets/{first_id}/more-time", headers={"X-Ticket-Token": first_token}
    )
    left = await api_client.delete(
        f"/api/v1/tickets/{first_id}", headers={"X-Ticket-Token": first_token}
    )
    again = await api_client.delete(
        f"/api/v1/tickets/{first_id}", headers={"X-Ticket-Token": first_token}
    )

    assert moved.status_code == 200
    assert moved.json()["position"] == 4
    assert left.json()["status"] == "left"
    assert again.status_code == 409


async def test_staff_endpoints_need_a_counter(api_client: AsyncClient, w: World) -> None:
    response = await api_client.post("/api/v1/staff/call-next", headers=w.headers)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_active_session"


async def test_staff_endpoints_need_login(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/staff/queue")

    assert response.status_code == 401


async def test_counter_cannot_be_used_by_two_staff(
    api_client: AsyncClient, w: World, db_session: AsyncSession
) -> None:
    await start_counter(api_client, w)
    other = await make_user(db_session, branch_id=w.branch.id)
    token, _ = create_access_token(other.id, "staff")

    response = await api_client.post(
        "/api/v1/staff/sessions",
        json={"counter_id": w.counter.id},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "counter_busy"


async def test_staff_cannot_use_a_counter_of_another_branch(
    api_client: AsyncClient, w: World, db_session: AsyncSession
) -> None:
    other_branch = await make_branch(db_session)
    service = await make_service(db_session, other_branch)
    foreign_counter = await make_counter(db_session, other_branch, [service])

    response = await api_client.post(
        "/api/v1/staff/sessions", json={"counter_id": foreign_counter.id}, headers=w.headers
    )

    assert response.status_code == 403


async def test_end_session_and_transfer(api_client: AsyncClient, w: World) -> None:
    ticket_id, token = await customer_joins(api_client, w, w.general)
    await start_counter(api_client, w)
    await api_client.post("/api/v1/staff/call-next", headers=w.headers)

    moved = await api_client.post(
        f"/api/v1/staff/tickets/{ticket_id}/transfer",
        json={"service_id": w.accounts.id},
        headers=w.headers,
    )
    old = await api_client.get(f"/api/v1/tickets/{ticket_id}", headers={"X-Ticket-Token": token})
    ended = await api_client.delete("/api/v1/staff/sessions/current", headers=w.headers)
    after = await api_client.get("/api/v1/staff/sessions/current", headers=w.headers)

    assert moved.status_code == 200
    assert moved.json()["code"] == "B-001"
    assert old.json()["status"] == "transferred"
    assert old.json()["next_ticket_id"] == moved.json()["id"]
    assert ended.status_code == 204
    assert after.status_code == 409


async def test_staff_branch_lists_services_and_counters(
    api_client: AsyncClient, w: World, db_session: AsyncSession
) -> None:
    second = await make_counter(db_session, w.branch, [w.general], name="Counter 2")
    colleague = await make_user(
        db_session, branch_id=w.branch.id, role=UserRole.STAFF, full_name="Sara Al-Harthy"
    )
    colleague_token, _ = create_access_token(colleague.id, "staff")
    await api_client.post(
        "/api/v1/staff/sessions",
        json={"counter_id": second.id},
        headers={"Authorization": f"Bearer {colleague_token}"},
    )
    await start_counter(api_client, w)

    response = await api_client.get("/api/v1/staff/branch", headers=w.headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["branch"]["slug"] == "muscat-main"
    assert [s["prefix"] for s in body["services"]] == ["A", "B"]
    counters = {c["name"]: c for c in body["counters"]}
    assert counters["Counter 1"]["mine"] is True
    assert counters["Counter 2"] == {
        "id": second.id,
        "name": "Counter 2",
        "services": [{"id": w.general.id, "name_en": w.general.name_en, "prefix": "A"}],
        "busy": True,
        "occupied_by": "Sara Al-Harthy",
        "mine": False,
    }


async def test_staff_branch_for_admin_needs_a_branch(
    api_client: AsyncClient, w: World, db_session: AsyncSession
) -> None:
    admin = await make_user(db_session, role=UserRole.ADMIN, branch_id=None)
    token, _ = create_access_token(admin.id, "admin")
    headers = {"Authorization": f"Bearer {token}"}

    without = await api_client.get("/api/v1/staff/branch", headers=headers)
    chosen = await api_client.get(
        "/api/v1/staff/branch", params={"branch_id": w.branch.id}, headers=headers
    )
    missing = await api_client.get(
        "/api/v1/staff/branch", params={"branch_id": 999_999}, headers=headers
    )

    assert without.status_code == 409
    assert without.json()["error"]["code"] == "branch_required"
    assert chosen.json()["branch"]["id"] == w.branch.id
    assert missing.status_code == 404


async def test_missed_customers_can_be_recalled_from_the_queue(
    api_client: AsyncClient, w: World
) -> None:
    ticket_id, _ = await customer_joins(api_client, w, w.general)
    await start_counter(api_client, w)
    await api_client.post("/api/v1/staff/call-next", headers=w.headers)
    await api_client.post(f"/api/v1/staff/tickets/{ticket_id}/no-show", headers=w.headers)

    view = (await api_client.get("/api/v1/staff/queue", headers=w.headers)).json()

    assert view["current"] is None
    assert [t["code"] for t in view["missed"]] == ["A-001"]
    assert view["missed"][0]["finished_at"] is not None
    assert view["no_show_hold_min"] == w.branch.no_show_hold_min

    recalled = await api_client.post(f"/api/v1/staff/tickets/{ticket_id}/recall", headers=w.headers)
    assert recalled.json()["status"] == "called"
    view = (await api_client.get("/api/v1/staff/queue", headers=w.headers)).json()
    assert view["missed"] == []
    assert view["current"]["code"] == "A-001"
