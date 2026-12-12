"""Shared FastAPI dependencies: database session, current user and role checks."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import get_settings
from app.core.errors import ForbiddenError, RateLimitedError, UnauthorizedError
from app.core.redis import get_redis
from app.core.security import InvalidTokenError, decode_access_token
from app.db.models import StaffSession, User, UserRole
from app.db.session import get_session
from app.repositories import users as users_repo
from app.services import staff_sessions

SessionDep = Annotated[AsyncSession, Depends(get_session)]

bearer_scheme = HTTPBearer(auto_error=False, description="JWT from POST /api/v1/auth/login")


async def get_current_user(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    if credentials is None:
        raise UnauthorizedError("Authentication required.", code="not_authenticated")
    try:
        payload = decode_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise UnauthorizedError("Invalid or expired token.", code="invalid_token") from exc

    user = await users_repo.get_by_id(session, payload.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Invalid or expired token.", code="invalid_token")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: UserRole) -> Callable[[User], Awaitable[User]]:
    """Dependency factory: allow only users with one of the given roles."""
    allowed = set(roles)

    async def checker(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise ForbiddenError("You do not have permission to do this.")
        return user

    return checker


StaffUser = Annotated[User, Depends(require_roles(UserRole.STAFF, UserRole.ADMIN))]
AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]


async def get_staff_session(session: SessionDep, user: StaffUser) -> StaffSession:
    """The counter session of the logged-in staff member; 409 if they have not chosen one."""
    return await staff_sessions.require_open(session, user)


CurrentStaffSession = Annotated[StaffSession, Depends(get_staff_session)]

TicketToken = Annotated[
    str | None,
    Header(
        alias="X-Ticket-Token",
        description="Token returned when the ticket was created (stored on the device)",
    ),
]


async def limit_joins(request: Request, redis: Annotated[Redis, Depends(get_redis)]) -> None:
    """Allow a limited number of joins per client IP address per window."""
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    result = await rate_limit.hit(
        redis,
        f"rate:join:{client_ip}",
        settings.join_rate_limit,
        settings.join_rate_window_seconds,
    )
    if not result.allowed:
        raise RateLimitedError(
            "Too many tickets requested. Please wait a moment and try again.",
            headers={"Retry-After": str(result.retry_after)},
        )
