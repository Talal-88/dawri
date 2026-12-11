"""Queue tickets, the per-day number counters and the audit log."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin
from app.db.models.branch import Counter, Service
from app.db.models.enums import ACTIVE_TICKET_STATUSES, TicketStatus

_ACTIVE_SQL = ", ".join(f"'{status.value}'" for status in ACTIVE_TICKET_STATUSES)


class Ticket(CreatedAtMixin, Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"))
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(10))
    service_day: Mapped[date] = mapped_column(Date)
    status: Mapped[TicketStatus] = mapped_column(
        Enum(
            TicketStatus,
            native_enum=False,
            length=20,
            values_callable=lambda e: [m.value for m in e],
            validate_strings=True,
            create_constraint=True,
            name="ticket_status",
        ),
        default=TicketStatus.WAITING,
    )
    device_token_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    # Position key in the queue. Usually the join time; "more time" and transfers move it.
    priority_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    more_time_used: Mapped[bool] = mapped_column(Boolean, default=False)
    recall_count: Mapped[int] = mapped_column(Integer, default=0)
    counter_id: Mapped[int | None] = mapped_column(
        ForeignKey("counters.id", ondelete="SET NULL"), default=None
    )
    called_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    transferred_from_id: Mapped[int | None] = mapped_column(
        ForeignKey("tickets.id", ondelete="SET NULL"), default=None
    )
    called_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    served_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    service: Mapped[Service] = relationship()
    counter: Mapped[Counter | None] = relationship()

    __table_args__ = (
        UniqueConstraint("service_id", "service_day", "number"),
        CheckConstraint("number > 0", name="number_positive"),
        CheckConstraint("recall_count >= 0", name="recall_count_non_negative"),
        # Used by "call next": waiting tickets of a service in queue order.
        Index("ix_tickets_queue", "service_id", "status", "priority_at", "id"),
        Index("ix_tickets_branch_day", "branch_id", "service_day"),
        # One active ticket per device per branch.
        Index(
            "uq_tickets_active_device",
            "branch_id",
            "device_token_hash",
            unique=True,
            postgresql_where=text(f"device_token_hash IS NOT NULL AND status IN ({_ACTIVE_SQL})"),
        ),
    )


class DailyCounter(Base):
    """Last ticket number issued for a service on a day. Locked while incrementing."""

    __tablename__ = "daily_counters"

    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    last_number: Mapped[int] = mapped_column(Integer, default=0)


class AuditLog(CreatedAtMixin, Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    branch_id: Mapped[int | None] = mapped_column(
        ForeignKey("branches.id", ondelete="CASCADE"), default=None
    )
    ticket_id: Mapped[int | None] = mapped_column(
        ForeignKey("tickets.id", ondelete="SET NULL"), default=None
    )
    action: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    __table_args__ = (Index("ix_audit_logs_branch_created", "branch_id", "created_at"),)
