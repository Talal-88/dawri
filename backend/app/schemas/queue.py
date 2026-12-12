"""Request and response models for the queue (customer and staff)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import BranchStatus, TicketStatus


class BranchPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    status: BranchStatus
    timezone: str


class ServicePublic(BaseModel):
    id: int
    name_en: str
    name_ar: str
    prefix: str
    is_open: bool = Field(description="Accepting new tickets right now")
    waiting_count: int
    estimated_wait_min: int


class JoinRequest(BaseModel):
    service_id: int = Field(gt=0)


class TicketPublic(BaseModel):
    """What a customer sees on their phone."""

    id: int
    code: str
    status: TicketStatus
    branch_slug: str
    service_id: int
    service_name_en: str
    service_name_ar: str
    position: int | None = Field(description="1 means next in line; null when not waiting")
    people_ahead: int | None
    estimated_wait_min: int | None
    now_serving: str | None = Field(description="Last ticket called in this service today")
    counter_name: str | None
    more_time_used: bool
    next_ticket_id: int | None = Field(description="The new ticket after a transfer")
    created_at: datetime
    called_at: datetime | None


class JoinResponse(BaseModel):
    ticket: TicketPublic
    token: str = Field(description="Keep this on the device; it proves ownership of the ticket")


class ServiceBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name_en: str
    prefix: str


class StaffSessionCreate(BaseModel):
    counter_id: int = Field(gt=0)


class StaffSessionRead(BaseModel):
    id: int
    counter_id: int
    counter_name: str
    services: list[ServiceBrief]
    started_at: datetime


class StaffTicket(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    status: TicketStatus
    service_id: int
    counter_id: int | None
    recall_count: int
    created_at: datetime
    called_at: datetime | None
    finished_at: datetime | None


class CallNextResponse(BaseModel):
    ticket: StaffTicket | None = Field(description="Null when nobody is waiting")


class StaffQueue(BaseModel):
    session: StaffSessionRead
    current: StaffTicket | None
    waiting: list[StaffTicket]
    missed: list[StaffTicket] = Field(
        description="No-shows of this counter that can still be recalled, newest first"
    )
    no_show_hold_min: int


class CounterOption(BaseModel):
    id: int
    name: str
    services: list[ServiceBrief]
    busy: bool = Field(description="Someone is working at this counter")
    occupied_by: str | None = Field(description="Name of the staff member working there")
    mine: bool = Field(description="The current user works at this counter")


class StaffBranch(BaseModel):
    """What a staff member needs before choosing a counter."""

    branch: BranchPublic
    services: list[ServiceBrief]
    counters: list[CounterOption]


class TransferRequest(BaseModel):
    service_id: int = Field(gt=0)


class DisplayEntry(BaseModel):
    code: str
    counter_name: str | None
    status: TicketStatus
    called_at: datetime | None


class DisplaySnapshot(BaseModel):
    branch_name: str
    called: list[DisplayEntry]
