from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Machine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "machines"

    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="available", index=True)
    engine_hours: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00")
    )
    service_interval_hours: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("250.00")
    )
    last_service_at_hours: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00")
    )
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_village_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    location_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    location_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Operator(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "operators"

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        index=True,
    )
    skills: Mapped[list[str]] = mapped_column(ARRAY(String(30)), nullable=False, default=list)
    hourly_rate: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("150.00")
    )
    shift_start: Mapped[time] = mapped_column(Time, nullable=False, default=time(6, 0))
    shift_end: Mapped[time] = mapped_column(Time, nullable=False, default=time(20, 0))
    works_days: Mapped[list[int]] = mapped_column(
        ARRAY(Integer), nullable=False, default=lambda: [0, 1, 2, 3, 4, 5, 6]
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    home_village_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


class OperatorLeave(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "operator_leaves"

    operator_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("operators.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_date: Mapped[date] = mapped_column(Date, nullable=False)
    to_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class ToolItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "tool_items"

    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    condition: Mapped[str] = mapped_column(String(40), nullable=False, default="good")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="in_store", index=True)


class FuelLog(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "fuel_logs"

    machine_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("machines.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="SET NULL", use_alter=True, name="fk_fuel_log_job"),
        nullable=True,
        index=True,
    )
    litres: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    meter_reading: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    filled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    filled_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )


class Breakdown(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "breakdowns"

    machine_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("machines.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="SET NULL", use_alter=True, name="fk_breakdown_job"),
        nullable=True,
        index=True,
    )
    reported_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    mechanic_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    engine_hours_at_report: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)


class ServiceLog(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "service_logs"

    machine_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("machines.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    at_engine_hours: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SparePart(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "spare_parts"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sku: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)
    qty_on_hand: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reorder_level: Mapped[int] = mapped_column(Integer, nullable=False, default=5)


class ServiceLogPart(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "service_log_parts"
    __table_args__ = (
        UniqueConstraint("service_log_id", "spare_part_id", name="uq_service_log_part"),
    )

    service_log_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("service_logs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    spare_part_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("spare_parts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    qty_used: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
