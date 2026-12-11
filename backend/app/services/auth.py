"""Authentication rules: credential checks and token issuing."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import UnauthorizedError
from app.core.logging import get_logger
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.db.models import User
from app.repositories import users as users_repo
from app.schemas.auth import TokenResponse

logger = get_logger(__name__)

INVALID_CREDENTIALS = "Incorrect email or password."


async def authenticate(session: AsyncSession, email: str, password: str) -> User:
    """Return the active user for these credentials or raise UnauthorizedError.

    The error message is the same for an unknown email, a wrong password and an inactive
    account, so the response does not reveal which accounts exist.
    """
    user = await users_repo.get_by_email(session, email)
    if user is None:
        verify_password(DUMMY_PASSWORD_HASH, password)
        logger.info("login_failed", reason="unknown_email")
        raise UnauthorizedError(INVALID_CREDENTIALS, code="invalid_credentials")

    if not verify_password(user.password_hash, password) or not user.is_active:
        logger.info("login_failed", reason="bad_password_or_inactive", user_id=user.id)
        raise UnauthorizedError(INVALID_CREDENTIALS, code="invalid_credentials")

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = datetime.now(UTC)
    await session.commit()
    logger.info("login_succeeded", user_id=user.id, role=user.role.value)
    return user


async def login(session: AsyncSession, email: str, password: str) -> TokenResponse:
    user = await authenticate(session, email, password)
    token, expires_in = create_access_token(user.id, user.role.value)
    return TokenResponse(access_token=token, expires_in=expires_in)
