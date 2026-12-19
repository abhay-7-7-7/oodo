"""Add AgriPulse demand intelligence tables and breakdowns.engine_hours_at_report.

Revision ID: 0009_agripulse
Revises: 0008_fieldproof
Create Date: 2026-12-19 19:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_agripulse"
down_revision: str | None = "0008_fieldproof"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rainfall_observations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("village_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("obs_date", sa.Date(), nullable=False),
        sa.Column("mm", sa.Numeric(precision=6, scale=1), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("sim_run_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["village_id"], ["villages.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "village_id",
            "obs_date",
            "source",
            "sim_run_id",
            name="uq_rainfall_obs_village_date_source_sim",
        ),
    )
    op.create_index("ix_rainfall_observations_village_id", "rainfall_observations", ["village_id"])
    op.create_index("ix_rainfall_observations_obs_date", "rainfall_observations", ["obs_date"])
    op.create_index("ix_rainfall_observations_sim_run_id", "rainfall_observations", ["sim_run_id"])
    op.create_index("ix_rainfall_obs_sim_date", "rainfall_observations", ["sim_run_id", "obs_date"])

    op.create_table(
        "rainfall_forecasts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("village_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("forecast_date", sa.Date(), nullable=False),
        sa.Column("mm", sa.Numeric(precision=6, scale=1), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("sim_run_id", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["village_id"], ["villages.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rainfall_forecasts_village_id", "rainfall_forecasts", ["village_id"])
    op.create_index("ix_rainfall_forecasts_forecast_date", "rainfall_forecasts", ["forecast_date"])
    op.create_index("ix_rainfall_forecasts_sim_run_id", "rainfall_forecasts", ["sim_run_id"])
    op.create_index(
        "ix_rainfall_fc_sim_date", "rainfall_forecasts", ["sim_run_id", "forecast_date"]
    )

    op.create_table(
        "rainfall_scenarios",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("definition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("built_in", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_rainfall_scenarios_name"),
    )

    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("scenario_id", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("sim_start_date", sa.Date(), nullable=False),
        sa.Column("sim_today", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["scenario_id"], ["rainfall_scenarios.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_simulation_runs_scenario_id", "simulation_runs", ["scenario_id"])
    op.create_index("ix_simulation_runs_status", "simulation_runs", ["status"])

    op.create_table(
        "agripulse_rules",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("rule_type", sa.String(length=30), nullable=False),
        sa.Column("crop", sa.String(length=40), nullable=False),
        sa.Column("service_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("threshold_mm", sa.Numeric(precision=6, scale=1), nullable=True),
        sa.Column("rolling_days", sa.Integer(), nullable=True),
        sa.Column("calendar_start_md", sa.String(length=5), nullable=True),
        sa.Column("calendar_length_days", sa.Integer(), nullable=True),
        sa.Column("demand_window_days", sa.Integer(), nullable=False),
        sa.Column("adoption_rate", sa.Numeric(precision=4, scale=2), nullable=False),
        sa.Column("daily_profile", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("follow_up_service_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("follow_up_area_pct", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["follow_up_service_id"], ["services.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["service_id"], ["services.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_agripulse_rules_name"),
    )
    op.create_index("ix_agripulse_rules_service_id", "agripulse_rules", ["service_id"])
    op.create_index("ix_agripulse_rules_active", "agripulse_rules", ["active"])

    op.create_table(
        "demand_triggers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("rule_id", sa.Integer(), nullable=False),
        sa.Column("village_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("detected_on", sa.Date(), nullable=False),
        sa.Column("cumulative_mm", sa.Numeric(precision=7, scale=1), nullable=False),
        sa.Column("threshold_mm", sa.Numeric(precision=6, scale=1), nullable=False),
        sa.Column("expected_cross_date", sa.Date(), nullable=True),
        sa.Column("window_start", sa.Date(), nullable=False),
        sa.Column("window_end", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("sim_run_id", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("season_key", sa.String(length=30), nullable=False),
        sa.Column("data_source", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["rule_id"], ["agripulse_rules.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["village_id"], ["villages.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "rule_id",
            "village_id",
            "kind",
            "sim_run_id",
            "season_key",
            name="uq_demand_triggers_rule_village_kind_sim_season",
        ),
    )
    op.create_index("ix_demand_triggers_rule_id", "demand_triggers", ["rule_id"])
    op.create_index("ix_demand_triggers_village_id", "demand_triggers", ["village_id"])
    op.create_index("ix_demand_triggers_status", "demand_triggers", ["status"])
    op.create_index("ix_demand_triggers_sim_run_id", "demand_triggers", ["sim_run_id"])
    op.create_index("ix_demand_triggers_status_sim", "demand_triggers", ["status", "sim_run_id"])

    op.create_table(
        "demand_estimates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("trigger_id", sa.Integer(), nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("village_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("service_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("registered_acres", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("served_acres", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("booked_acres", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("potential_acres", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("expected_acres", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("daily", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["service_id"], ["services.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["trigger_id"], ["demand_triggers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["village_id"], ["villages.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_demand_estimates_trigger_id", "demand_estimates", ["trigger_id"])
    op.create_index("ix_demand_estimates_village_id", "demand_estimates", ["village_id"])
    op.create_index("ix_demand_estimates_service_id", "demand_estimates", ["service_id"])

    op.create_table(
        "agripulse_plans",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("trigger_ids", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("window_start", sa.Date(), nullable=False),
        sa.Column("window_end", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("inputs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("demand", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("capacity", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("shortages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("bottlenecks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("recommendations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("proposed_allocations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("applied_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agripulse_plans_status", "agripulse_plans", ["status"])

    op.create_table(
        "weather_cache",
        sa.Column("key", sa.String(length=200), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ttl_minutes", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )

    op.create_table(
        "agripulse_settings",
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_assumption", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("key"),
    )

    op.add_column(
        "breakdowns",
        sa.Column("engine_hours_at_report", sa.Numeric(precision=10, scale=2), nullable=True),
    )
    op.execute(
        """
        UPDATE breakdowns b
        SET engine_hours_at_report = COALESCE(
            (
                SELECT j.end_meter
                FROM jobs j
                WHERE j.id = b.job_id AND j.end_meter IS NOT NULL
            ),
            (
                SELECT j.end_meter
                FROM jobs j
                WHERE j.primary_machine_id = b.machine_id
                  AND j.end_meter IS NOT NULL
                  AND COALESCE(j.ended_at, j.created_at) <= b.reported_at
                ORDER BY COALESCE(j.ended_at, j.created_at) DESC
                LIMIT 1
            ),
            (
                SELECT m.engine_hours
                FROM machines m
                WHERE m.id = b.machine_id
            )
        )
        WHERE b.engine_hours_at_report IS NULL;
        """
    )

    for tbl in (
        "rainfall_observations",
        "rainfall_forecasts",
        "rainfall_scenarios",
        "simulation_runs",
        "agripulse_rules",
        "demand_triggers",
        "demand_estimates",
        "agripulse_plans",
        "weather_cache",
        "agripulse_settings",
    ):
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")


def downgrade() -> None:
    op.drop_column("breakdowns", "engine_hours_at_report")
    op.drop_table("agripulse_settings")
    op.drop_table("weather_cache")
    op.drop_index("ix_agripulse_plans_status", table_name="agripulse_plans")
    op.drop_table("agripulse_plans")
    op.drop_index("ix_demand_estimates_service_id", table_name="demand_estimates")
    op.drop_index("ix_demand_estimates_village_id", table_name="demand_estimates")
    op.drop_index("ix_demand_estimates_trigger_id", table_name="demand_estimates")
    op.drop_table("demand_estimates")
    op.drop_index("ix_demand_triggers_status_sim", table_name="demand_triggers")
    op.drop_index("ix_demand_triggers_sim_run_id", table_name="demand_triggers")
    op.drop_index("ix_demand_triggers_status", table_name="demand_triggers")
    op.drop_index("ix_demand_triggers_village_id", table_name="demand_triggers")
    op.drop_index("ix_demand_triggers_rule_id", table_name="demand_triggers")
    op.drop_table("demand_triggers")
    op.drop_index("ix_agripulse_rules_active", table_name="agripulse_rules")
    op.drop_index("ix_agripulse_rules_service_id", table_name="agripulse_rules")
    op.drop_table("agripulse_rules")
    op.drop_index("ix_simulation_runs_status", table_name="simulation_runs")
    op.drop_index("ix_simulation_runs_scenario_id", table_name="simulation_runs")
    op.drop_table("simulation_runs")
    op.drop_table("rainfall_scenarios")
    op.drop_index("ix_rainfall_fc_sim_date", table_name="rainfall_forecasts")
    op.drop_index("ix_rainfall_forecasts_sim_run_id", table_name="rainfall_forecasts")
    op.drop_index("ix_rainfall_forecasts_forecast_date", table_name="rainfall_forecasts")
    op.drop_index("ix_rainfall_forecasts_village_id", table_name="rainfall_forecasts")
    op.drop_table("rainfall_forecasts")
    op.drop_index("ix_rainfall_obs_sim_date", table_name="rainfall_observations")
    op.drop_index("ix_rainfall_observations_sim_run_id", table_name="rainfall_observations")
    op.drop_index("ix_rainfall_observations_obs_date", table_name="rainfall_observations")
    op.drop_index("ix_rainfall_observations_village_id", table_name="rainfall_observations")
    op.drop_table("rainfall_observations")
