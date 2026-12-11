"""Branches, the services they offer and their counters."""

from datetime import time
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Table,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin
from app.db.models.enums import BranchStatus

if TYPE_CHECKING:
    from app.db.models.user import User

counter_services = Table(
    "counter_services",
    Base.metadata,
    Column("counter_id", ForeignKey("counters.id", ondelete="CASCADE"), primary_key=True),
    Column("service_id", ForeignKey("services.id", ondelete="CASCADE"), primary_key=True),
)


class Branch(CreatedAtMixin, Base):
    __tablename__ = "branches"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    timezone: Mapped[str] = mapped_column(String(60), default="Asia/Muscat")
    status: Mapped[BranchStatus] = mapped_column(
        Enum(
            BranchStatus,
            native_enum=False,
            length=20,
            values_callable=lambda e: [m.value for m in e],
            validate_strings=True,
            create_constraint=True,
            name="branch_status",
        ),
        default=BranchStatus.CLOSED,
    )
    no_show_hold_min: Mapped[int] = mapped_column(Integer, default=5)

    services: Mapped[list["Service"]] = relationship(
        back_populates="branch", cascade="all, delete-orphan", order_by="Service.prefix"
    )
    counters: Mapped[list["Counter"]] = relationship(
        back_populates="branch", cascade="all, delete-orphan", order_by="Counter.name"
    )
    users: Mapped[list["User"]] = relationship(back_populates="branch")

    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_format"),
        CheckConstraint("no_show_hold_min BETWEEN 0 AND 120", name="no_show_hold_range"),
    )


class Service(CreatedAtMixin, Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"))
    name_en: Mapped[str] = mapped_column(String(120))
    name_ar: Mapped[str] = mapped_column(String(120))
    prefix: Mapped[str] = mapped_column(String(3))
    opens_at: Mapped[time | None] = mapped_column(Time, default=None)
    closes_at: Mapped[time | None] = mapped_column(Time, default=None)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    default_service_min: Mapped[float] = mapped_column(Float, default=5.0)

    branch: Mapped[Branch] = relationship(back_populates="services")
    counters: Mapped[list["Counter"]] = relationship(
        secondary=counter_services, back_populates="services"
    )

    __table_args__ = (
        UniqueConstraint("branch_id", "prefix"),
        CheckConstraint("prefix ~ '^[A-Z]{1,3}$'", name="prefix_format"),
        CheckConstraint("default_service_min > 0", name="default_service_min_positive"),
    )


class Counter(CreatedAtMixin, Base):
    __tablename__ = "counters"

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    branch: Mapped[Branch] = relationship(back_populates="counters")
    services: Mapped[list[Service]] = relationship(
        secondary=counter_services, back_populates="counters"
    )

    __table_args__ = (UniqueConstraint("branch_id", "name"),)
