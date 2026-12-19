"""Initial schema for Dharti Agri Rentals.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-19 00:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Required for GiST exclusion constraint combining UUID equality and tstzrange overlap
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("CREATE SEQUENCE IF NOT EXISTS invoice_number_seq START 1")

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("email", sa.String(length=160), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("language", sa.String(length=5), nullable=False, server_default="hi"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_users_role", "users", ["role"])
    op.create_index("ix_users_phone", "users", ["phone"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "villages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("district", sa.String(length=120), nullable=False, server_default="Indore"),
        sa.Column("lat", sa.Numeric(9, 6), nullable=False),
        sa.Column("lng", sa.Numeric(9, 6), nullable=False),
        sa.Column("bigha_to_acre", sa.Numeric(8, 4), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_villages_name", "villages", ["name"])

    op.create_table(
        "farmer_groups",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column(
            "village_id",
            sa.Uuid(),
            sa.ForeignKey("villages.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("sarpanch_farmer_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_farmer_groups_village_id", "farmer_groups", ["village_id"])

    op.create_table(
        "services",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("billing_basis", sa.String(length=10), nullable=False),
        sa.Column("rate", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "throughput_acres_per_hour",
            sa.Numeric(8, 2),
            nullable=False,
            server_default="1.00",
        ),
        sa.Column("needs_operator", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_services_code", "services", ["code"], unique=True)

    op.create_table(
        "service_requirements",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "service_id",
            sa.Uuid(),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("machine_type", sa.String(length=30), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("service_id", "machine_type", name="uq_service_machine_type"),
    )
    op.create_index("ix_service_requirements_service_id", "service_requirements", ["service_id"])

    op.create_table(
        "group_rates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "group_id",
            sa.Uuid(),
            sa.ForeignKey("farmer_groups.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "service_id",
            sa.Uuid(),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rate", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("group_id", "service_id", name="uq_group_service_rate"),
    )
    op.create_index("ix_group_rates_group_id", "group_rates", ["group_id"])
    op.create_index("ix_group_rates_service_id", "group_rates", ["service_id"])

    op.create_table(
        "farmers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "village_id",
            sa.Uuid(),
            sa.ForeignKey("villages.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "group_id",
            sa.Uuid(),
            sa.ForeignKey("farmer_groups.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("address_note", sa.Text(), nullable=True),
        sa.Column("created_via", sa.String(length=20), nullable=False, server_default="phone"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_farmers_user_id", "farmers", ["user_id"], unique=True)
    op.create_index("ix_farmers_village_id", "farmers", ["village_id"])
    op.create_index("ix_farmers_group_id", "farmers", ["group_id"])

    op.create_foreign_key(
        "fk_group_sarpanch",
        "farmer_groups",
        "farmers",
        ["sarpanch_farmer_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "fields",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "farmer_id",
            sa.Uuid(),
            sa.ForeignKey("farmers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "village_id",
            sa.Uuid(),
            sa.ForeignKey("villages.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("area_acres", sa.Numeric(10, 4), nullable=False),
        sa.Column("entered_value", sa.Numeric(10, 4), nullable=False),
        sa.Column("entered_unit", sa.String(length=10), nullable=False),
        sa.Column("crop", sa.String(length=20), nullable=False, server_default="soybean"),
        sa.Column("lat", sa.Numeric(9, 6), nullable=True),
        sa.Column("lng", sa.Numeric(9, 6), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_fields_farmer_id", "fields", ["farmer_id"])
    op.create_index("ix_fields_village_id", "fields", ["village_id"])

    op.create_table(
        "machines",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("type", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="available"),
        sa.Column("engine_hours", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column(
            "service_interval_hours", sa.Numeric(10, 2), nullable=False, server_default="250.00"
        ),
        sa.Column(
            "last_service_at_hours", sa.Numeric(10, 2), nullable=False, server_default="0.00"
        ),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_machines_code", "machines", ["code"], unique=True)
    op.create_index("ix_machines_type", "machines", ["type"])
    op.create_index("ix_machines_status", "machines", ["status"])

    op.create_table(
        "operators",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("skills", postgresql.ARRAY(sa.String(length=30)), nullable=False),
        sa.Column("hourly_rate", sa.Numeric(12, 2), nullable=False, server_default="150.00"),
        sa.Column("shift_start", sa.Time(), nullable=False, server_default="06:00:00"),
        sa.Column("shift_end", sa.Time(), nullable=False, server_default="20:00:00"),
        sa.Column("works_days", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_operators_user_id", "operators", ["user_id"], unique=True)

    op.create_table(
        "operator_leaves",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "operator_id",
            sa.Uuid(),
            sa.ForeignKey("operators.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_date", sa.Date(), nullable=False),
        sa.Column("to_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_operator_leaves_operator_id", "operator_leaves", ["operator_id"])

    op.create_table(
        "tool_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("condition", sa.String(length=40), nullable=False, server_default="good"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="in_store"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_tool_items_code", "tool_items", ["code"], unique=True)
    op.create_index("ix_tool_items_type", "tool_items", ["type"])
    op.create_index("ix_tool_items_status", "tool_items", ["status"])

    op.create_table(
        "bookings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "farmer_id",
            sa.Uuid(),
            sa.ForeignKey("farmers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "field_id",
            sa.Uuid(),
            sa.ForeignKey("fields.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "service_id",
            sa.Uuid(),
            sa.ForeignKey("services.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "group_id",
            sa.Uuid(),
            sa.ForeignKey("farmer_groups.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source", sa.String(length=30), nullable=False, server_default="phone"),
        sa.Column("requested_date", sa.Date(), nullable=False),
        sa.Column("preferred_window_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("preferred_window_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("area_acres", sa.Numeric(10, 4), nullable=False),
        sa.Column("est_duration_minutes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="requested"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "parent_booking_id",
            sa.Uuid(),
            sa.ForeignKey("bookings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_bookings_farmer_id", "bookings", ["farmer_id"])
    op.create_index("ix_bookings_field_id", "bookings", ["field_id"])
    op.create_index("ix_bookings_service_id", "bookings", ["service_id"])
    op.create_index("ix_bookings_requested_date", "bookings", ["requested_date"])
    op.create_index("ix_bookings_status", "bookings", ["status"])
    op.create_index("ix_bookings_parent_booking_id", "bookings", ["parent_booking_id"])

    op.create_table(
        "booking_allocations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "booking_id",
            sa.Uuid(),
            sa.ForeignKey("bookings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("resource_type", sa.String(length=20), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("during", postgresql.TSTZRANGE(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_booking_allocations_booking_id", "booking_allocations", ["booking_id"])
    op.create_index("ix_booking_allocations_resource_type", "booking_allocations", ["resource_type"])
    op.create_index("ix_booking_allocations_resource_id", "booking_allocations", ["resource_id"])
    op.create_index("ix_booking_allocations_status", "booking_allocations", ["status"])
    op.create_index(
        "ix_booking_allocations_resource_active",
        "booking_allocations",
        ["resource_id", "status"],
    )
    # Final DB-level double-booking guarantee
    op.execute(
        """
        ALTER TABLE booking_allocations
        ADD CONSTRAINT excl_booking_allocations_no_overlap
        EXCLUDE USING gist (resource_id WITH =, during WITH &&)
        WHERE (status = 'active')
        """
    )

    op.create_table(
        "inbound_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("channel", sa.String(length=30), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column(
            "farmer_id",
            sa.Uuid(),
            sa.ForeignKey("farmers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("media_url", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="new"),
        sa.Column(
            "booking_id",
            sa.Uuid(),
            sa.ForeignKey("bookings.id", ondelete="SET NULL", name="fk_inbound_booking"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_inbound_requests_channel", "inbound_requests", ["channel"])
    op.create_index("ix_inbound_requests_phone", "inbound_requests", ["phone"])
    op.create_index("ix_inbound_requests_farmer_id", "inbound_requests", ["farmer_id"])
    op.create_index("ix_inbound_requests_status", "inbound_requests", ["status"])

    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "booking_id",
            sa.Uuid(),
            sa.ForeignKey("bookings.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "operator_id",
            sa.Uuid(),
            sa.ForeignKey("operators.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "primary_machine_id",
            sa.Uuid(),
            sa.ForeignKey("machines.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("start_meter", sa.Numeric(10, 2), nullable=True),
        sa.Column("end_meter", sa.Numeric(10, 2), nullable=True),
        sa.Column("area_done_acres", sa.Numeric(10, 4), nullable=True),
        sa.Column(
            "photo_urls",
            postgresql.ARRAY(sa.String(length=500)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="assigned"),
        sa.Column("farmer_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirm_method", sa.String(length=30), nullable=True),
        sa.Column("farmer_note", sa.Text(), nullable=True),
        sa.Column("verified_area_acres", sa.Numeric(10, 4), nullable=True),
        sa.Column("billable_hours", sa.Numeric(10, 2), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_jobs_booking_id", "jobs", ["booking_id"], unique=True)
    op.create_index("ix_jobs_operator_id", "jobs", ["operator_id"])
    op.create_index("ix_jobs_primary_machine_id", "jobs", ["primary_machine_id"])
    op.create_index("ix_jobs_status", "jobs", ["status"])

    op.create_table(
        "job_downtime",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("billable", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_job_downtime_job_id", "job_downtime", ["job_id"])

    op.create_table(
        "fuel_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "machine_id",
            sa.Uuid(),
            sa.ForeignKey("machines.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("jobs.id", ondelete="SET NULL", name="fk_fuel_log_job"),
            nullable=True,
        ),
        sa.Column("litres", sa.Numeric(10, 2), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("meter_reading", sa.Numeric(10, 2), nullable=False),
        sa.Column("filled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "filled_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_fuel_logs_machine_id", "fuel_logs", ["machine_id"])
    op.create_index("ix_fuel_logs_job_id", "fuel_logs", ["job_id"])

    op.create_table(
        "breakdowns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "machine_id",
            sa.Uuid(),
            sa.ForeignKey("machines.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("jobs.id", ondelete="SET NULL", name="fk_breakdown_job"),
            nullable=True,
        ),
        sa.Column(
            "reported_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "mechanic_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_breakdowns_machine_id", "breakdowns", ["machine_id"])
    op.create_index("ix_breakdowns_job_id", "breakdowns", ["job_id"])

    op.create_table(
        "service_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "machine_id",
            sa.Uuid(),
            sa.ForeignKey("machines.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("at_engine_hours", sa.Numeric(10, 2), nullable=False),
        sa.Column("cost", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("performed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_service_logs_machine_id", "service_logs", ["machine_id"])

    op.create_table(
        "spare_parts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("sku", sa.String(length=60), nullable=False),
        sa.Column("qty_on_hand", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reorder_level", sa.Integer(), nullable=False, server_default="5"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_spare_parts_sku", "spare_parts", ["sku"], unique=True)

    op.create_table(
        "service_log_parts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "service_log_id",
            sa.Uuid(),
            sa.ForeignKey("service_logs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "spare_part_id",
            sa.Uuid(),
            sa.ForeignKey("spare_parts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("qty_used", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("service_log_id", "spare_part_id", name="uq_service_log_part"),
    )
    op.create_index("ix_service_log_parts_service_log_id", "service_log_parts", ["service_log_id"])
    op.create_index("ix_service_log_parts_spare_part_id", "service_log_parts", ["spare_part_id"])

    op.create_table(
        "tool_rentals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tool_item_id",
            sa.Uuid(),
            sa.ForeignKey("tool_items.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "farmer_id",
            sa.Uuid(),
            sa.ForeignKey("farmers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("checked_out_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("out_condition", sa.String(length=40), nullable=False),
        sa.Column("in_condition", sa.String(length=40), nullable=True),
        sa.Column("deposit_amount", sa.Numeric(12, 2), nullable=False, server_default="1000.00"),
        sa.Column("damage_deduction", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("late_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("late_fee", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("deposit_refunded", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_tool_rentals_tool_item_id", "tool_rentals", ["tool_item_id"])
    op.create_index("ix_tool_rentals_farmer_id", "tool_rentals", ["farmer_id"])
    op.create_index("ix_tool_rentals_due_at", "tool_rentals", ["due_at"])

    op.create_table(
        "invoices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("number", sa.String(length=40), nullable=False),
        sa.Column(
            "farmer_id",
            sa.Uuid(),
            sa.ForeignKey("farmers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="issued"),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("total", sa.Numeric(12, 2), nullable=False),
        sa.Column("paid", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("balance", sa.Numeric(12, 2), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("promised_date", sa.Date(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_invoices_number", "invoices", ["number"], unique=True)
    op.create_index("ix_invoices_farmer_id", "invoices", ["farmer_id"])
    op.create_index("ix_invoices_source_type", "invoices", ["source_type"])
    op.create_index("ix_invoices_source_id", "invoices", ["source_id"])
    op.create_index("ix_invoices_status", "invoices", ["status"])
    op.create_index("ix_invoices_due_date", "invoices", ["due_date"])

    op.create_table(
        "invoice_lines",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("qty", sa.Numeric(12, 4), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("rate", sa.Numeric(12, 2), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_invoice_lines_invoice_id", "invoice_lines", ["invoice_id"])

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("invoices.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "farmer_id",
            sa.Uuid(),
            sa.ForeignKey("farmers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("is_reversed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reversed_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_payments_invoice_id", "payments", ["invoice_id"])
    op.create_index("ix_payments_farmer_id", "payments", ["farmer_id"])

    op.create_table(
        "expenses",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("category", sa.String(length=30), nullable=False),
        sa.Column(
            "machine_id",
            sa.Uuid(),
            sa.ForeignKey("machines.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_expenses_category", "expenses", ["category"])
    op.create_index("ix_expenses_machine_id", "expenses", ["machine_id"])
    op.create_index("ix_expenses_date", "expenses", ["date"])

    op.create_table(
        "loans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "machine_id",
            sa.Uuid(),
            sa.ForeignKey("machines.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("lender", sa.String(length=160), nullable=False),
        sa.Column("principal", sa.Numeric(12, 2), nullable=False),
        sa.Column("emi_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("due_day", sa.Integer(), nullable=False),
        sa.Column("emis_remaining", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_loans_machine_id", "loans", ["machine_id"])

    op.create_table(
        "loan_payments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "loan_id",
            sa.Uuid(),
            sa.ForeignKey("loans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_loan_payments_loan_id", "loan_payments", ["loan_id"])

    op.create_table(
        "subsidies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "machine_id",
            sa.Uuid(),
            sa.ForeignKey("machines.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("scheme", sa.String(length=160), nullable=False),
        sa.Column("claim_pct", sa.Numeric(5, 2), nullable=False, server_default="40.00"),
        sa.Column("eligible_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="not_filed"),
        sa.Column("filed_on", sa.Date(), nullable=True),
        sa.Column("received_on", sa.Date(), nullable=True),
        sa.Column("received_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_subsidies_machine_id", "subsidies", ["machine_id"])
    op.create_index("ix_subsidies_status", "subsidies", ["status"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "farmer_id",
            sa.Uuid(),
            sa.ForeignKey("farmers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("channel", sa.String(length=20), nullable=False, server_default="whatsapp"),
        sa.Column("template_key", sa.String(length=80), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False, server_default="hi"),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("related_type", sa.String(length=40), nullable=True),
        sa.Column("related_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_notifications_farmer_id", "notifications", ["farmer_id"])
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_template_key", "notifications", ["template_key"])
    op.create_index("ix_notifications_status", "notifications", ["status"])

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "actor_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("entity", sa.String(length=60), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("before", postgresql.JSONB(), nullable=True),
        sa.Column("after", postgresql.JSONB(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_audit_log_actor_id", "audit_log", ["actor_id"])
    op.create_index("ix_audit_log_entity", "audit_log", ["entity"])
    op.create_index("ix_audit_log_entity_id", "audit_log", ["entity_id"])
    op.create_index("ix_audit_log_action", "audit_log", ["action"])
    op.create_index("ix_audit_log_at", "audit_log", ["at"])

    op.create_table(
        "report_shares",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("token", sa.String(length=120), nullable=False),
        sa.Column("scope", sa.String(length=60), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_report_shares_token", "report_shares", ["token"], unique=True)


def downgrade() -> None:
    op.drop_table("report_shares")
    op.drop_table("audit_log")
    op.drop_table("notifications")
    op.drop_table("subsidies")
    op.drop_table("loan_payments")
    op.drop_table("loans")
    op.drop_table("expenses")
    op.drop_table("payments")
    op.drop_table("invoice_lines")
    op.drop_table("invoices")
    op.drop_table("tool_rentals")
    op.drop_table("service_log_parts")
    op.drop_table("spare_parts")
    op.drop_table("service_logs")
    op.drop_table("breakdowns")
    op.drop_table("fuel_logs")
    op.drop_table("job_downtime")
    op.drop_table("jobs")
    op.drop_table("inbound_requests")
    op.drop_table("booking_allocations")
    op.drop_table("bookings")
    op.drop_table("tool_items")
    op.drop_table("operator_leaves")
    op.drop_table("operators")
    op.drop_table("machines")
    op.drop_table("fields")
    op.drop_constraint("fk_group_sarpanch", "farmer_groups", type_="foreignkey")
    op.drop_table("farmers")
    op.drop_table("group_rates")
    op.drop_table("service_requirements")
    op.drop_table("services")
    op.drop_table("farmer_groups")
    op.drop_table("villages")
    op.drop_table("users")
    op.execute("DROP SEQUENCE IF EXISTS invoice_number_seq")
