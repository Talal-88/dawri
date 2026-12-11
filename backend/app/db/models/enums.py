"""Enumerations stored as constrained strings in the database."""

from enum import StrEnum


class BranchStatus(StrEnum):
    OPEN = "open"
    PAUSED = "paused"
    CLOSED = "closed"


class UserRole(StrEnum):
    STAFF = "staff"
    ADMIN = "admin"


class TicketStatus(StrEnum):
    WAITING = "waiting"
    CALLED = "called"
    SERVING = "serving"
    SERVED = "served"
    NO_SHOW = "no_show"
    EXPIRED = "expired"
    LEFT = "left"
    TRANSFERRED = "transferred"


# A device may hold only one ticket in these states per branch.
ACTIVE_TICKET_STATUSES = (
    TicketStatus.WAITING,
    TicketStatus.CALLED,
    TicketStatus.SERVING,
    TicketStatus.NO_SHOW,
)
