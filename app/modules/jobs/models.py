from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, Uuid
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Job(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "jobs"

    booking_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bookings.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        index=True,
    )
    operator_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("operators.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    primary_machine_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("machines.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    start_meter: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    end_meter: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    area_done_acres: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    photo_urls: Mapped[list[str]] = mapped_column(ARRAY(String(500)), nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="assigned", index=True)
    farmer_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    confirm_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    farmer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_area_acres: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    billable_hours: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    current_record_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "job_records.id", ondelete="SET NULL", use_alter=True, name="fk_jobs_current_record"
        ),
        nullable=True,
        index=True,
    )


class JobDowntime(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "job_downtime"

    job_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    billable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
