"""Password hashing (Argon2id) and JWT access tokens."""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"

_hasher = PasswordHasher()  # Argon2id with the library's recommended parameters


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with older parameters and should be upgraded."""
    return _hasher.check_needs_rehash(password_hash)


# Hash of a random value, verified when the user does not exist so that a login attempt with an
# unknown email takes as long as one with a wrong password.
DUMMY_PASSWORD_HASH = _hasher.hash("dawri-timing-equaliser")


@dataclass(frozen=True)
class TokenPayload:
    user_id: int
    role: str
    expires_at: datetime


class InvalidTokenError(Exception):
    """The token is missing, malformed, expired or signed with another key."""


def create_access_token(
    user_id: int, role: str, *, expires_delta: timedelta | None = None
) -> tuple[str, int]:
    """Return the signed token and its lifetime in seconds."""
    settings = get_settings()
    lifetime = expires_delta or timedelta(minutes=settings.jwt_expire_minutes)
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + lifetime,
        "type": "access",
    }
    token = jwt.encode(claims, settings.jwt_secret, algorithm=JWT_ALGORITHM)
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> TokenPayload:
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp", "role"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError(str(exc)) from exc

    if claims.get("type") != "access":
        raise InvalidTokenError("Not an access token")
    try:
        user_id = int(claims["sub"])
    except (TypeError, ValueError) as exc:
        raise InvalidTokenError("Invalid subject") from exc

    return TokenPayload(
        user_id=user_id,
        role=str(claims["role"]),
        expires_at=datetime.fromtimestamp(claims["exp"], tz=UTC),
    )


# ---- Anonymous ticket tokens (see docs/adr/0003-anonymous-ticket-tokens.md) ----


def generate_ticket_token() -> str:
    return secrets.token_urlsafe(32)


def hash_ticket_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def ticket_token_matches(token: str, token_hash: str | None) -> bool:
    if token_hash is None:
        return False
    return hmac.compare_digest(hash_ticket_token(token), token_hash)
