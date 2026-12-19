from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Village(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "villages"

    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    district: Mapped[str] = mapped_column(String(120), nullable=False, default="Indore")
    lat: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    lng: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    bigha_to_acre: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    is_depot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)


class FarmerGroup(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "farmer_groups"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    village_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    sarpanch_farmer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("farmers.id", ondelete="SET NULL", use_alter=True, name="fk_group_sarpanch"),
        nullable=True,
    )

    rates: Mapped[list["GroupRate"]] = relationship(
        back_populates="group",
        cascade="all, delete-orphan",
    )


class GroupRate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "group_rates"
    __table_args__ = (UniqueConstraint("group_id", "service_id", name="uq_group_service_rate"),)

    group_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("farmer_groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    service_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("services.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    group: Mapped[FarmerGroup] = relationship(back_populates="rates")


class Farmer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "farmers"

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        index=True,
    )
    village_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    group_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("farmer_groups.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    address_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_via: Mapped[str] = mapped_column(String(20), nullable=False, default="phone")


class Field(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "fields"

    farmer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("farmers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    village_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    area_acres: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    entered_value: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    entered_unit: Mapped[str] = mapped_column(String(10), nullable=False)
    crop: Mapped[str] = mapped_column(String(20), nullable=False, default="soybean")
    lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)


class Service(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "services"

    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    billing_basis: Mapped[str] = mapped_column(String(10), nullable=False)
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    throughput_acres_per_hour: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False, default=Decimal("1.00")
    )
    needs_operator: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    requirements: Mapped[list["ServiceRequirement"]] = relationship(
        back_populates="service",
        cascade="all, delete-orphan",
    )


class ServiceRequirement(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "service_requirements"
    __table_args__ = (
        UniqueConstraint("service_id", "machine_type", name="uq_service_machine_type"),
    )

    service_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("services.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    machine_type: Mapped[str] = mapped_column(String(30), nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    service: Mapped[Service] = relationship(back_populates="requirements")
