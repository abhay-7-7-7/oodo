"""Add missing foreign-key and composite query indexes.

Revision ID: 0004_fk_indexes
Revises: 0003_enable_rls
Create Date: 2026-12-19 02:10:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_fk_indexes"
down_revision: str | None = "0003_enable_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEXES: list[tuple[str, str, str]] = [
    # Missing foreign-key indexes
    ("ix_bookings_created_by", "bookings", "created_by"),
    ("ix_bookings_group_id", "bookings", "group_id"),
    ("ix_breakdowns_reported_by", "breakdowns", "reported_by"),
    ("ix_breakdowns_mechanic_id", "breakdowns", "mechanic_id"),
    ("ix_farmer_groups_sarpanch_farmer_id", "farmer_groups", "sarpanch_farmer_id"),
    ("ix_fuel_logs_filled_by", "fuel_logs", "filled_by"),
    ("ix_inbound_requests_booking_id", "inbound_requests", "booking_id"),
    ("ix_payments_received_by", "payments", "received_by"),
    # Composite query indexes (existing single/composite indexes are not duplicated)
    ("ix_bookings_status_requested_date", "bookings", "status, requested_date"),
    ("ix_jobs_operator_id_status", "jobs", "operator_id, status"),
    ("ix_invoices_farmer_id_status", "invoices", "farmer_id, status"),
    ("ix_audit_log_entity_entity_id", "audit_log", "entity, entity_id"),
]


def upgrade() -> None:
    for name, table, cols in INDEXES:
        op.execute(f'CREATE INDEX IF NOT EXISTS "{name}" ON "{table}" ({cols})')


def downgrade() -> None:
    for name, _table, _cols in reversed(INDEXES):
        op.execute(f'DROP INDEX IF EXISTS "{name}"')
