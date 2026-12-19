"""FairQueue tables, bookings.deadline, indexes, and RLS.

Revision ID: 0005_fairqueue
Revises: 0004_fk_indexes
Create Date: 2026-12-19 02:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_fairqueue"
down_revision: str | None = "0004_fk_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("bookings", sa.Column("deadline", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_bookings_deadline", "bookings", ["deadline"])
    op.create_index("ix_bookings_status_deadline", "bookings", ["status", "deadline"])

    op.create_table(
        "crop_windows",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("crop", sa.String(length=30), nullable=False),
        sa.Column(
            "service_id",
            sa.Uuid(),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("window_days", sa.Integer(), nullable=False),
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
        sa.UniqueConstraint("crop", "service_id", name="uq_crop_windows_crop_service"),
    )
    op.create_index("ix_crop_windows_crop", "crop_windows", ["crop"])
    op.create_index("ix_crop_windows_service_id", "crop_windows", ["service_id"])

    op.create_table(
        "fairqueue_config",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("weights", postgresql.JSONB(), nullable=False),
        sa.Column("params", postgresql.JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("note", sa.Text(), nullable=True),
    )
    op.create_index("ix_fairqueue_config_version", "fairqueue_config", ["version"], unique=True)
    op.create_index("ix_fairqueue_config_is_active", "fairqueue_config", ["is_active"])
    op.create_index(
        "uq_fairqueue_config_single_active",
        "fairqueue_config",
        ["is_active"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )

    op.create_table(
        "queue_overrides",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "booking_id",
            sa.Uuid(),
            sa.ForeignKey("bookings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "revoked_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("revoke_reason", sa.Text(), nullable=True),
    )
    op.create_index("ix_queue_overrides_booking_id", "queue_overrides", ["booking_id"])
    op.create_index("ix_queue_overrides_created_at", "queue_overrides", ["created_at"])

    op.create_table(
        "fairqueue_decisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "booking_id",
            sa.Uuid(),
            sa.ForeignKey("bookings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("config_version", sa.Integer(), nullable=False),
        sa.Column("score", sa.Numeric(8, 6), nullable=False),
        sa.Column("factors", postgresql.JSONB(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("queue_size", sa.Integer(), nullable=False),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("skip_reason", sa.Text(), nullable=True),
    )
    op.create_index("ix_fairqueue_decisions_booking_id", "fairqueue_decisions", ["booking_id"])
    op.create_index("ix_fairqueue_decisions_decided_at", "fairqueue_decisions", ["decided_at"])

    # Enable RLS with no policies on the new tables (matches 0003_enable_rls)
    for table in ("crop_windows", "fairqueue_config", "queue_overrides", "fairqueue_decisions"):
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_table("fairqueue_decisions")
    op.drop_table("queue_overrides")
    op.drop_table("fairqueue_config")
    op.drop_table("crop_windows")
    op.drop_index("ix_bookings_status_deadline", table_name="bookings")
    op.drop_index("ix_bookings_deadline", table_name="bookings")
    op.drop_column("bookings", "deadline")
