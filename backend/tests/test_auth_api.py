"""Login, current user and role checks against a real database."""

from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, StaffUser
from app.core.errors import register_error_handlers
from app.core.security import create_access_token, hash_password
from app.db.models import User, UserRole
from app.db.session import get_session
from tests.factories import make_user

pytestmark = pytest.mark.integration

PASSWORD = "Correct-Horse-9"


@pytest.fixture
async def staff(db_session: AsyncSession) -> User:
    return await make_user(
        db_session,
        email="staff@dawri.test",
        password_hash=hash_password(PASSWORD),
        role=UserRole.STAFF,
    )


@pytest.fixture
async def admin(db_session: AsyncSession) -> User:
    return await make_user(
        db_session,
        email="admin@dawri.test",
        password_hash=hash_password(PASSWORD),
        role=UserRole.ADMIN,
    )


def auth_header(user: User) -> dict[str, str]:
    token, _ = create_access_token(user.id, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def test_login_returns_a_bearer_token(api_client: AsyncClient, staff: User) -> None:
    response = await api_client.post(
        "/api/v1/auth/login", json={"email": "staff@dawri.test", "password": PASSWORD}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert body["access_token"].count(".") == 2


async def test_login_is_case_insensitive_for_email(api_client: AsyncClient, staff: User) -> None:
    response = await api_client.post(
        "/api/v1/auth/login", json={"email": "  STAFF@Dawri.TEST ", "password": PASSWORD}
    )

    assert response.status_code == 200


async def test_login_records_last_login(
    api_client: AsyncClient, staff: User, db_session: AsyncSession
) -> None:
    await api_client.post(
        "/api/v1/auth/login", json={"email": "staff@dawri.test", "password": PASSWORD}
    )

    await db_session.refresh(staff)
    assert staff.last_login_at is not None


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("staff@dawri.test", "wrong-password"),
        ("nobody@dawri.test", PASSWORD),
    ],
)
async def test_bad_credentials_give_the_same_401(
    api_client: AsyncClient, staff: User, email: str, password: str
) -> None:
    response = await api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )

    assert response.status_code == 401
    assert response.json()["error"] == {
        "code": "invalid_credentials",
        "message": "Incorrect email or password.",
        "details": None,
    }


async def test_inactive_user_cannot_log_in(
    api_client: AsyncClient, staff: User, db_session: AsyncSession
) -> None:
    staff.is_active = False
    await db_session.flush()

    response = await api_client.post(
        "/api/v1/auth/login", json={"email": "staff@dawri.test", "password": PASSWORD}
    )

    assert response.status_code == 401


async def test_login_rejects_an_invalid_email(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/auth/login", json={"email": "not-an-email", "password": "x"}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_me_returns_the_current_user(api_client: AsyncClient, admin: User) -> None:
    response = await api_client.get("/api/v1/auth/me", headers=auth_header(admin))

    assert response.status_code == 200
    assert response.json() == {
        "id": admin.id,
        "email": "admin@dawri.test",
        "full_name": "Test User",
        "role": "admin",
        "branch_id": None,
        "is_active": True,
    }


async def test_me_without_token_is_401(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


async def test_me_with_expired_token_is_401(api_client: AsyncClient, staff: User) -> None:
    token, _ = create_access_token(staff.id, "staff", expires_delta=timedelta(seconds=-5))

    response = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


async def test_token_stops_working_when_user_is_deactivated(
    api_client: AsyncClient, staff: User, db_session: AsyncSession
) -> None:
    headers = auth_header(staff)
    staff.is_active = False
    await db_session.flush()

    response = await api_client.get("/api/v1/auth/me", headers=headers)

    assert response.status_code == 401


async def test_token_for_a_deleted_user_is_401(api_client: AsyncClient) -> None:
    token, _ = create_access_token(999_999, "admin")

    response = await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


@pytest.fixture
async def roles_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """A small app with one staff route and one admin route to test role checks."""
    test_app = FastAPI()
    register_error_handlers(test_app)

    @test_app.get("/staff-only")
    async def staff_only(user: StaffUser) -> dict[str, str]:
        return {"role": user.role.value}

    @test_app.get("/admin-only")
    async def admin_only(user: AdminUser) -> dict[str, str]:
        return {"role": user.role.value}

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    test_app.dependency_overrides[get_session] = override_session
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as http_client:
        yield http_client


async def test_staff_can_use_staff_routes(roles_client: AsyncClient, staff: User) -> None:
    response = await roles_client.get("/staff-only", headers=auth_header(staff))

    assert response.status_code == 200


async def test_admin_can_use_staff_routes(roles_client: AsyncClient, admin: User) -> None:
    response = await roles_client.get("/staff-only", headers=auth_header(admin))

    assert response.status_code == 200


async def test_staff_cannot_use_admin_routes(roles_client: AsyncClient, staff: User) -> None:
    response = await roles_client.get("/admin-only", headers=auth_header(staff))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


async def test_admin_can_use_admin_routes(roles_client: AsyncClient, admin: User) -> None:
    response = await roles_client.get("/admin-only", headers=auth_header(admin))

    assert response.status_code == 200
