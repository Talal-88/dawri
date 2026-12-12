"""Admin API: branches, services, counters, staff, status, QR codes and the audit log."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, verify_password
from app.db.models import User, UserRole
from app.realtime.broker import RecordingBroker
from tests.factories import make_branch, make_counter, make_service, make_user

pytestmark = pytest.mark.integration


@pytest.fixture
async def admin(db_session: AsyncSession) -> User:
    return await make_user(db_session, role=UserRole.ADMIN, branch_id=None, full_name="Admin")


def auth(user: User) -> dict[str, str]:
    token, _ = create_access_token(user.id, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def test_only_admins_can_use_the_admin_api(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    branch = await make_branch(db_session)
    staff = await make_user(db_session, branch_id=branch.id)

    anonymous = await api_client.get("/api/v1/admin/branches")
    as_staff = await api_client.get("/api/v1/admin/branches", headers=auth(staff))

    assert anonymous.status_code == 401
    assert as_staff.status_code == 403


async def test_create_and_update_a_branch(api_client: AsyncClient, admin: User) -> None:
    created = await api_client.post(
        "/api/v1/admin/branches",
        json={"name": "Sohar Branch", "slug": "sohar", "timezone": "Asia/Muscat"},
        headers=auth(admin),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "closed"
    assert body["join_url"] == "http://localhost:8080/b/sohar"

    duplicate = await api_client.post(
        "/api/v1/admin/branches", json={"name": "Other", "slug": "sohar"}, headers=auth(admin)
    )
    bad_zone = await api_client.post(
        "/api/v1/admin/branches",
        json={"name": "Other", "slug": "other", "timezone": "Mars/Base"},
        headers=auth(admin),
    )
    bad_slug = await api_client.post(
        "/api/v1/admin/branches", json={"name": "Other", "slug": "Bad Slug"}, headers=auth(admin)
    )
    updated = await api_client.patch(
        f"/api/v1/admin/branches/{body['id']}",
        json={"name": "Sohar Main", "no_show_hold_min": 8},
        headers=auth(admin),
    )

    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "slug_taken"
    assert bad_zone.status_code == 422
    assert bad_slug.status_code == 422
    assert updated.json()["name"] == "Sohar Main"
    assert updated.json()["no_show_hold_min"] == 8
    listed = await api_client.get("/api/v1/admin/branches", headers=auth(admin))
    assert "sohar" in [b["slug"] for b in listed.json()]


async def test_branch_status_controls_joining_and_notifies_screens(
    api_client: AsyncClient,
    db_session: AsyncSession,
    admin: User,
    recorded_events: RecordingBroker,
) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)

    paused = await api_client.post(
        f"/api/v1/admin/branches/{branch.id}/status", json={"status": "paused"}, headers=auth(admin)
    )
    join = await api_client.post(
        f"/api/v1/branches/{branch.slug}/tickets", json={"service_id": service.id}
    )

    assert paused.json()["status"] == "paused"
    assert join.status_code == 400
    assert join.json()["error"]["code"] == "branch_not_open"
    assert recorded_events.events[-1].reason == "branch_status"

    await api_client.post(
        f"/api/v1/admin/branches/{branch.id}/status", json={"status": "open"}, headers=auth(admin)
    )
    join = await api_client.post(
        f"/api/v1/branches/{branch.slug}/tickets", json={"service_id": service.id}
    )
    assert join.status_code == 201


async def test_qr_code_png_and_svg(
    api_client: AsyncClient, db_session: AsyncSession, admin: User
) -> None:
    branch = await make_branch(db_session, slug="qr-branch")

    png = await api_client.get(f"/api/v1/admin/branches/{branch.id}/qr.png", headers=auth(admin))
    svg = await api_client.get(f"/api/v1/admin/branches/{branch.id}/qr.svg", headers=auth(admin))
    other = await api_client.get(f"/api/v1/admin/branches/{branch.id}/qr.gif", headers=auth(admin))
    missing = await api_client.get("/api/v1/admin/branches/999999/qr.png", headers=auth(admin))

    assert png.status_code == 200
    assert png.headers["content-type"] == "image/png"
    assert png.content.startswith(b"\x89PNG")
    assert 'filename="dawri-qr-branch.png"' in png.headers["content-disposition"]
    assert svg.headers["content-type"].startswith("image/svg+xml")
    assert svg.text.startswith("<svg")
    assert other.status_code == 404
    assert missing.status_code == 404


async def test_services_crud(
    api_client: AsyncClient, db_session: AsyncSession, admin: User
) -> None:
    branch = await make_branch(db_session)
    url = f"/api/v1/admin/branches/{branch.id}/services"
    payload = {"name_en": "General", "name_ar": "عام", "prefix": "A", "default_service_min": 4}

    created = await api_client.post(url, json=payload, headers=auth(admin))
    duplicate = await api_client.post(url, json=payload, headers=auth(admin))
    bad_hours = await api_client.post(
        url,
        json={**payload, "prefix": "B", "opens_at": "17:00", "closes_at": "08:00"},
        headers=auth(admin),
    )
    service_id = created.json()["id"]
    updated = await api_client.patch(
        f"/api/v1/admin/services/{service_id}",
        json={"opens_at": "08:00", "closes_at": "14:00", "is_active": False},
        headers=auth(admin),
    )
    cleared = await api_client.patch(
        f"/api/v1/admin/services/{service_id}",
        json={"opens_at": None, "closes_at": None},
        headers=auth(admin),
    )
    reversed_hours = await api_client.patch(
        f"/api/v1/admin/services/{service_id}",
        json={"opens_at": "15:00", "closes_at": "09:00"},
        headers=auth(admin),
    )

    assert created.status_code == 201, created.text
    assert duplicate.json()["error"]["code"] == "prefix_taken"
    assert bad_hours.status_code == 422
    assert updated.json()["opens_at"] == "08:00:00"
    assert updated.json()["is_active"] is False
    assert cleared.json()["opens_at"] is None
    assert reversed_hours.json()["error"]["code"] == "invalid_hours"
    listed = await api_client.get(url, headers=auth(admin))
    assert [s["prefix"] for s in listed.json()] == ["A"]


async def test_counters_crud(
    api_client: AsyncClient, db_session: AsyncSession, admin: User
) -> None:
    branch = await make_branch(db_session)
    other_branch = await make_branch(db_session)
    general = await make_service(db_session, branch, prefix="A")
    accounts = await make_service(db_session, branch, prefix="B")
    foreign = await make_service(db_session, other_branch, prefix="Z")
    url = f"/api/v1/admin/branches/{branch.id}/counters"

    created = await api_client.post(
        url, json={"name": "Counter 7", "service_ids": [general.id]}, headers=auth(admin)
    )
    duplicate = await api_client.post(url, json={"name": "Counter 7"}, headers=auth(admin))
    wrong_service = await api_client.post(
        url, json={"name": "Counter 8", "service_ids": [foreign.id]}, headers=auth(admin)
    )
    counter_id = created.json()["id"]
    updated = await api_client.patch(
        f"/api/v1/admin/counters/{counter_id}",
        json={"name": "Counter 7A", "service_ids": [general.id, accounts.id]},
        headers=auth(admin),
    )

    assert created.status_code == 201, created.text
    assert [s["prefix"] for s in created.json()["services"]] == ["A"]
    assert duplicate.json()["error"]["code"] == "counter_name_taken"
    assert wrong_service.json()["error"]["code"] == "service_not_in_branch"
    assert updated.json()["name"] == "Counter 7A"
    assert sorted(s["prefix"] for s in updated.json()["services"]) == ["A", "B"]


async def test_counter_in_use_cannot_be_deactivated(
    api_client: AsyncClient, db_session: AsyncSession, admin: User
) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    counter = await make_counter(db_session, branch, [service])
    staff = await make_user(db_session, branch_id=branch.id)
    await api_client.post(
        "/api/v1/staff/sessions", json={"counter_id": counter.id}, headers=auth(staff)
    )

    response = await api_client.patch(
        f"/api/v1/admin/counters/{counter.id}", json={"is_active": False}, headers=auth(admin)
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "counter_in_use"


async def test_users_crud(api_client: AsyncClient, db_session: AsyncSession, admin: User) -> None:
    branch = await make_branch(db_session)
    payload = {
        "email": " New.Staff@Example.com ",
        "full_name": "New Staff",
        "role": "staff",
        "branch_id": branch.id,
        "password": "long-enough-1",
    }

    created = await api_client.post("/api/v1/admin/users", json=payload, headers=auth(admin))
    duplicate = await api_client.post("/api/v1/admin/users", json=payload, headers=auth(admin))
    short = await api_client.post(
        "/api/v1/admin/users",
        json={**payload, "email": "x@example.com", "password": "short"},
        headers=auth(admin),
    )
    no_branch = await api_client.post(
        "/api/v1/admin/users",
        json={**payload, "email": "y@example.com", "branch_id": None},
        headers=auth(admin),
    )

    assert created.status_code == 201, created.text
    body = created.json()
    assert body["email"] == "new.staff@example.com"
    assert "password" not in body
    assert "password_hash" not in body
    assert duplicate.json()["error"]["code"] == "email_taken"
    assert short.status_code == 422
    assert no_branch.status_code == 422

    reset = await api_client.patch(
        f"/api/v1/admin/users/{body['id']}",
        json={"password": "a-new-password-2", "full_name": "Renamed"},
        headers=auth(admin),
    )
    assert reset.json()["full_name"] == "Renamed"
    user = await db_session.get(User, body["id"])
    assert user is not None
    await db_session.refresh(user)
    assert verify_password("a-new-password-2", user.password_hash)

    login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "new.staff@example.com", "password": "a-new-password-2"},
    )
    assert login.status_code == 200


async def test_deactivating_staff_ends_their_counter_session(
    api_client: AsyncClient, db_session: AsyncSession, admin: User
) -> None:
    branch = await make_branch(db_session)
    service = await make_service(db_session, branch)
    counter = await make_counter(db_session, branch, [service])
    staff = await make_user(db_session, branch_id=branch.id)
    headers = auth(staff)
    await api_client.post(
        "/api/v1/staff/sessions", json={"counter_id": counter.id}, headers=headers
    )

    await api_client.patch(
        f"/api/v1/admin/users/{staff.id}", json={"is_active": False}, headers=auth(admin)
    )

    assert (await api_client.get("/api/v1/staff/queue", headers=headers)).status_code == 401
    branch_view = await api_client.get(
        "/api/v1/staff/branch", params={"branch_id": branch.id}, headers=auth(admin)
    )
    assert branch_view.json()["counters"][0]["busy"] is False


async def test_admin_cannot_lock_themselves_out(api_client: AsyncClient, admin: User) -> None:
    deactivate = await api_client.patch(
        f"/api/v1/admin/users/{admin.id}", json={"is_active": False}, headers=auth(admin)
    )
    demote = await api_client.patch(
        f"/api/v1/admin/users/{admin.id}", json={"role": "staff"}, headers=auth(admin)
    )

    assert deactivate.json()["error"]["code"] == "cannot_change_self"
    assert demote.json()["error"]["code"] == "cannot_change_self"


async def test_audit_log_lists_admin_and_staff_actions_with_paging(
    api_client: AsyncClient, db_session: AsyncSession, admin: User
) -> None:
    branch = await make_branch(db_session)
    for status in ("paused", "open", "closed"):
        await api_client.post(
            f"/api/v1/admin/branches/{branch.id}/status",
            json={"status": status},
            headers=auth(admin),
        )
    await api_client.post(
        f"/api/v1/admin/branches/{branch.id}/services",
        json={"name_en": "General", "name_ar": "عام", "prefix": "A"},
        headers=auth(admin),
    )

    first = await api_client.get(
        "/api/v1/admin/audit-logs",
        params={"branch_id": branch.id, "limit": 3},
        headers=auth(admin),
    )
    body = first.json()
    second = await api_client.get(
        "/api/v1/admin/audit-logs",
        params={"branch_id": branch.id, "limit": 3, "before_id": body["next_before_id"]},
        headers=auth(admin),
    )
    only_status = await api_client.get(
        "/api/v1/admin/audit-logs",
        params={"branch_id": branch.id, "action": "branch_status"},
        headers=auth(admin),
    )

    assert [e["action"] for e in body["items"]] == [
        "service_created",
        "branch_status",
        "branch_status",
    ]
    assert body["items"][0]["actor_name"] == "Admin"
    assert body["next_before_id"] is not None
    assert [e["payload"]["status"] for e in second.json()["items"]] == ["paused"]
    assert second.json()["next_before_id"] is None
    assert len(only_status.json()["items"]) == 3
