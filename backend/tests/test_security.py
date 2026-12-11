"""Unit tests for password hashing and JWT handling."""

from datetime import timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import (
    JWT_ALGORITHM,
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)


def test_hash_is_argon2id_and_not_the_password() -> None:
    hashed = hash_password("s3cret-pass")

    assert hashed.startswith("$argon2id$")
    assert "s3cret-pass" not in hashed


def test_same_password_gives_different_hashes() -> None:
    assert hash_password("same") != hash_password("same")


def test_verify_password() -> None:
    hashed = hash_password("correct horse")

    assert verify_password(hashed, "correct horse")
    assert not verify_password(hashed, "wrong horse")


def test_verify_password_with_a_broken_hash_returns_false() -> None:
    assert not verify_password("not-a-hash", "anything")


def test_fresh_hash_does_not_need_rehash() -> None:
    assert not password_needs_rehash(hash_password("x"))


def test_token_round_trip() -> None:
    token, expires_in = create_access_token(42, "admin")

    payload = decode_access_token(token)

    assert payload.user_id == 42
    assert payload.role == "admin"
    assert expires_in == get_settings().jwt_expire_minutes * 60


def test_expired_token_is_rejected() -> None:
    token, _ = create_access_token(1, "staff", expires_delta=timedelta(seconds=-1))

    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_token_signed_with_another_key_is_rejected() -> None:
    forged = jwt.encode(
        {"sub": "1", "role": "admin", "exp": 9_999_999_999, "type": "access"},
        "another-secret-key-that-is-long-enough-1234",
        algorithm=JWT_ALGORITHM,
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(forged)


def test_token_without_access_type_is_rejected() -> None:
    token = jwt.encode(
        {"sub": "1", "role": "admin", "exp": 9_999_999_999},
        get_settings().jwt_secret,
        algorithm=JWT_ALGORITHM,
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_token_with_non_numeric_subject_is_rejected() -> None:
    token = jwt.encode(
        {"sub": "abc", "role": "admin", "exp": 9_999_999_999, "type": "access"},
        get_settings().jwt_secret,
        algorithm=JWT_ALGORITHM,
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_garbage_token_is_rejected() -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token("not.a.token")
