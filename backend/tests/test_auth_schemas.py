"""Unit tests for login input validation."""

import pytest
from pydantic import ValidationError

from app.schemas.auth import LoginRequest


def test_email_is_trimmed_and_lower_cased() -> None:
    body = LoginRequest(email="  Admin@Dawri.TEST ", password="x")

    assert body.email == "admin@dawri.test"


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@b", "two@@signs.com", "spa ce@x.com"])
def test_invalid_emails_are_rejected(email: str) -> None:
    with pytest.raises(ValidationError):
        LoginRequest(email=email, password="x")


def test_empty_password_is_rejected() -> None:
    with pytest.raises(ValidationError):
        LoginRequest(email="a@b.com", password="")
