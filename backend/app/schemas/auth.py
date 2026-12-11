"""Authentication request and response models."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import UserRole

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalise_email(value: str) -> str:
    email = value.strip().lower()
    if not EMAIL_PATTERN.match(email):
        raise ValueError("Enter a valid email address.")
    return email


class LoginRequest(BaseModel):
    email: str = Field(max_length=254, examples=["admin@dawri.test"])
    password: str = Field(min_length=1, max_length=128)

    _normalise_email = field_validator("email")(normalise_email)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - token scheme name, not a secret
    expires_in: int = Field(description="Lifetime of the token in seconds")


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: UserRole
    branch_id: int | None
    is_active: bool
