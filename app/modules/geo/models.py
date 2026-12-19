from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Depot(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "depots"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    village_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    lat: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    lng: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)


class VillageRoad(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "village_roads"
    __table_args__ = (
        UniqueConstraint("village_a_id", "village_b_id", name="uq_village_roads_pair"),
        CheckConstraint("village_a_id < village_b_id", name="ck_village_roads_canonical_order"),
        CheckConstraint("distance_km > 0", name="ck_village_roads_positive_distance"),
        CheckConstraint("condition_factor >= 1", name="ck_village_roads_condition_factor"),
    )

    village_a_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    village_b_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    distance_km: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False)
    road_type: Mapped[str] = mapped_column(String(30), nullable=False, default="district_road")
    condition_factor: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, default=Decimal("1.000")
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)


class SpeedProfile(Base, TimestampMixin):
    __tablename__ = "speed_profiles"

    machine_type: Mapped[str] = mapped_column(String(40), primary_key=True)
    speed_kmph: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class GeoSetting(Base, TimestampMixin):
    __tablename__ = "geo_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)


class TravelTime(Base, TimestampMixin):
    """Precomputed all-pairs shortest-path cache (nodes include villages and depots)."""

    __tablename__ = "travel_times"

    from_village_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    to_village_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    distance_km: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False)
    base_minutes: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    path: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    version: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
