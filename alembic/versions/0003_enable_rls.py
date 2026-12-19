"""Enable Row Level Security on all tables with no policies.

The backend connects directly as the postgres role (which bypasses RLS).
Enabling RLS with no policies blocks Supabase's anon/authenticated REST API.

Revision ID: 0003_enable_rls
Revises: 0002_geo_route
Create Date: 2026-12-19 02:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_enable_rls"
down_revision: str | None = "0002_geo_route"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ALL_TABLES = [
    "users",
    "villages",
    "farmer_groups",
    "group_rates",
    "farmers",
    "fields",
    "services",
    "service_requirements",
    "machines",
    "operators",
    "operator_leaves",
    "tool_items",
    "inbound_requests",
    "bookings",
    "booking_allocations",
    "jobs",
    "job_downtime",
    "fuel_logs",
    "breakdowns",
    "service_logs",
    "spare_parts",
    "service_log_parts",
    "tool_rentals",
    "invoices",
    "invoice_lines",
    "payments",
    "expenses",
    "loans",
    "loan_payments",
    "subsidies",
    "notifications",
    "audit_log",
    "report_shares",
    "depots",
    "village_roads",
    "speed_profiles",
    "geo_settings",
    "travel_times",
]


def upgrade() -> None:
    for table in ALL_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    for table in ALL_TABLES:
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
