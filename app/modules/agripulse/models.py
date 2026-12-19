"""SQLAlchemy 2.0 ORM models for AgriPulse."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.time_utils import now_utc


class RainfallObservation(Base):
    __tablename__ = "rainfall_observations"
    __table_args__ = (
        UniqueConstraint(
            "village_id",
            "obs_date",
            "source",
            "sim_run_id",
            name="uq_rainfall_obs_village_date_source_sim",
        ),
        Index("ix_rainfall_obs_sim_date", "sim_run_id", "obs_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    village_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    obs_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    mm: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="simulated")
    sim_run_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0, index=True)
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_utc
    )


class RainfallForecast(Base):
    __tablename__ = "rainfall_forecasts"
    __table_args__ = (Index("ix_rainfall_fc_sim_date", "sim_run_id", "forecast_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    village_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    mm: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_utc
    )
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="simulated")
    sim_run_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0, index=True)


class RainfallScenario(Base):
    __tablename__ = "rainfall_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    built_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class SimulationRun(Base):
    __tablename__ = "simulation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("rainfall_scenarios.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    seed: Mapped[int] = mapped_column(Integer, nullable=False, default=42)
    sim_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    sim_today: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_utc
    )


class AgriPulseRule(Base):
    __tablename__ = "agripulse_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    rule_type: Mapped[str] = mapped_column(String(30), nullable=False)
    crop: Mapped[str] = mapped_column(String(40), nullable=False)
    service_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    threshold_mm: Mapped[Decimal | None] = mapped_column(Numeric(6, 1), nullable=True)
    rolling_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    calendar_start_md: Mapped[str | None] = mapped_column(String(5), nullable=True)
    calendar_length_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    demand_window_days: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    adoption_rate: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), nullable=False, default=Decimal("0.60")
    )
    daily_profile: Mapped[list[float]] = mapped_column(JSONB, nullable=False)
    follow_up_service_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("services.id", ondelete="SET NULL"),
        nullable=True,
    )
    follow_up_area_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_utc
    )


class DemandTrigger(Base):
    __tablename__ = "demand_triggers"
    __table_args__ = (
        UniqueConstraint(
            "rule_id",
            "village_id",
            "kind",
            "sim_run_id",
            "season_key",
            name="uq_demand_triggers_rule_village_kind_sim_season",
        ),
        Index("ix_demand_triggers_status_sim", "status", "sim_run_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("agripulse_rules.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    village_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    detected_on: Mapped[date] = mapped_column(Date, nullable=False)
    cumulative_mm: Mapped[Decimal] = mapped_column(
        Numeric(7, 1), nullable=False, default=Decimal("0.0")
    )
    threshold_mm: Mapped[Decimal] = mapped_column(
        Numeric(6, 1), nullable=False, default=Decimal("0.0")
    )
    expected_cross_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    window_start: Mapped[date] = mapped_column(Date, nullable=False)
    window_end: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open", index=True)
    sim_run_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0, index=True)
    season_key: Mapped[str] = mapped_column(String(30), nullable=False)
    data_source: Mapped[str] = mapped_column(String(30), nullable=False, default="simulated")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_utc
    )


class DemandEstimate(Base):
    __tablename__ = "demand_estimates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trigger_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("demand_triggers.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_utc
    )
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    village_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("villages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    service_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    registered_acres: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    served_acres: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    booked_acres: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    potential_acres: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    expected_acres: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    daily: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)


class AgriPulsePlan(Base):
    __tablename__ = "agripulse_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trigger_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), nullable=False, default=list)
    window_start: Mapped[date] = mapped_column(Date, nullable=False)
    window_end: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", index=True)
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_utc
    )
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    demand: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    capacity: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    shortages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    bottlenecks: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    recommendations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    proposed_allocations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    applied_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class WeatherCache(Base):
    __tablename__ = "weather_cache"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_utc
    )
    ttl_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=180)


class AgriPulseSetting(Base):
    __tablename__ = "agripulse_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    is_assumption: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_utc
    )
