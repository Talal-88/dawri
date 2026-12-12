"""Request and response models for the admin API."""

from datetime import datetime, time
from typing import Any, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.db.models import BranchStatus, UserRole
from app.schemas.auth import normalise_email
from app.schemas.queue import ServiceBrief

SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
PREFIX_PATTERN = r"^[A-Z]{1,3}$"
MIN_PASSWORD_LENGTH = 10


def _valid_timezone(value: str | None) -> str | None:
    if value is None:
        return value
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Unknown time zone, use a name such as Asia/Muscat") from exc
    return value


# ---- Branches ----


class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=60, pattern=SLUG_PATTERN)
    timezone: str = Field(default="Asia/Muscat", max_length=60)
    no_show_hold_min: int = Field(default=5, ge=0, le=120)

    _tz = field_validator("timezone")(_valid_timezone)


class BranchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=60, pattern=SLUG_PATTERN)
    timezone: str | None = Field(default=None, max_length=60)
    no_show_hold_min: int | None = Field(default=None, ge=0, le=120)

    _tz = field_validator("timezone")(_valid_timezone)


class BranchStatusUpdate(BaseModel):
    status: BranchStatus


class BranchAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    timezone: str
    status: BranchStatus
    no_show_hold_min: int
    join_url: str = Field(description="Public link encoded in the branch's QR code")
    created_at: datetime


# ---- Services ----


def _check_hours(opens_at: time | None, closes_at: time | None) -> None:
    if opens_at is not None and closes_at is not None and opens_at >= closes_at:
        raise ValueError("opens_at must be before closes_at")


class ServiceCreate(BaseModel):
    name_en: str = Field(min_length=2, max_length=120)
    name_ar: str = Field(min_length=2, max_length=120)
    prefix: str = Field(pattern=PREFIX_PATTERN)
    opens_at: time | None = None
    closes_at: time | None = None
    default_service_min: float = Field(default=5.0, gt=0, le=240)

    @model_validator(mode="after")
    def hours_in_order(self) -> Self:
        _check_hours(self.opens_at, self.closes_at)
        return self


class ServiceUpdate(BaseModel):
    name_en: str | None = Field(default=None, min_length=2, max_length=120)
    name_ar: str | None = Field(default=None, min_length=2, max_length=120)
    prefix: str | None = Field(default=None, pattern=PREFIX_PATTERN)
    opens_at: time | None = None
    closes_at: time | None = None
    default_service_min: float | None = Field(default=None, gt=0, le=240)
    is_active: bool | None = None


class ServiceAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    branch_id: int
    name_en: str
    name_ar: str
    prefix: str
    opens_at: time | None
    closes_at: time | None
    default_service_min: float
    is_active: bool


# ---- Counters ----


class CounterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    service_ids: list[int] = Field(default_factory=list)


class CounterUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    service_ids: list[int] | None = None
    is_active: bool | None = None


class CounterAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    branch_id: int
    name: str
    is_active: bool
    services: list[ServiceBrief]


# ---- Users ----


class UserCreate(BaseModel):
    email: str = Field(max_length=254)
    full_name: str = Field(min_length=2, max_length=120)
    role: UserRole = UserRole.STAFF
    branch_id: int | None = None
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)

    _email = field_validator("email")(normalise_email)

    @model_validator(mode="after")
    def staff_need_a_branch(self) -> Self:
        if self.role == UserRole.STAFF and self.branch_id is None:
            raise ValueError("Staff accounts need a branch")
        return self


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: UserRole | None = None
    branch_id: int | None = None
    is_active: bool | None = None
    password: str | None = Field(
        default=None,
        min_length=MIN_PASSWORD_LENGTH,
        max_length=128,
        description="Set a new password",
    )


class UserAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: UserRole
    branch_id: int | None
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


# ---- Audit log ----


class AuditEntry(BaseModel):
    id: int
    created_at: datetime
    action: str
    actor_user_id: int | None
    actor_name: str | None
    branch_id: int | None
    ticket_id: int | None
    payload: dict[str, Any]


class AuditPage(BaseModel):
    items: list[AuditEntry]
    next_before_id: int | None = Field(description="Pass as before_id to get the next page")
