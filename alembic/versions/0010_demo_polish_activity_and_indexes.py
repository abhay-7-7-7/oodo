"""Add activity_events table with RLS and performance query indexes.

Revision ID: 0010_demo_polish_activity_and_indexes
Revises: 0009_agripulse
Create Date: 2026-12-19 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_demo_polish_activity_and_indexes"
down_revision: str | None = "0009_agripulse"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXTRA_INDEXES: list[tuple[str, str, str]] = [
    ("ix_bookings_requested_date", "bookings", "requested_date"),
    ("ix_tool_rentals_returned_at", "tool_rentals", "returned_at"),
    ("ix_notifications_farmer_created", "notifications", "farmer_id, created_at"),
    ("ix_demand_triggers_village_status", "demand_triggers", "village_id, status"),
]


def upgrade() -> None:
    op.create_table(
        "activity_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("module", sa.String(length=32), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_name", sa.String(length=120), nullable=True),
        sa.Column("title_en", sa.String(length=200), nullable=False),
        sa.Column("title_hi", sa.String(length=240), nullable=False),
        sa.Column("detail_en", sa.Text(), nullable=False),
        sa.Column("detail_hi", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=True),
        sa.Column("entity_id", sa.String(length=64), nullable=True),
        sa.Column("farmer_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="info"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["farmer_id"], ["farmers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_activity_events_id", "activity_events", ["id"])
    op.create_index("ix_activity_events_at", "activity_events", ["at"])
    op.create_index("ix_activity_events_module", "activity_events", ["module"])
    op.create_index("ix_activity_events_module_id", "activity_events", ["module", "id"])
    op.create_index("ix_activity_events_entity_type", "activity_events", ["entity_type"])
    op.create_index("ix_activity_events_entity_id", "activity_events", ["entity_id"])
    op.create_index("ix_activity_events_farmer_id", "activity_events", ["farmer_id"])

    op.execute("ALTER TABLE activity_events ENABLE ROW LEVEL SECURITY;")

    for name, table, cols in EXTRA_INDEXES:
        op.execute(f'CREATE INDEX IF NOT EXISTS "{name}" ON "{table}" ({cols})')


def downgrade() -> None:
    for name, _table, _cols in reversed(EXTRA_INDEXES):
        op.execute(f'DROP INDEX IF EXISTS "{name}"')
    op.drop_index("ix_activity_events_farmer_id", table_name="activity_events")
    op.drop_index("ix_activity_events_entity_id", table_name="activity_events")
    op.drop_index("ix_activity_events_entity_type", table_name="activity_events")
    op.drop_index("ix_activity_events_module_id", table_name="activity_events")
    op.drop_index("ix_activity_events_module", table_name="activity_events")
    op.drop_index("ix_activity_events_at", table_name="activity_events")
    op.drop_index("ix_activity_events_id", table_name="activity_events")
    op.drop_table("activity_events")
