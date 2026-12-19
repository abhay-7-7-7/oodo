"""GeoRoute tables and booking_allocations.village_id.

Revision ID: 0002_geo_route
Revises: 0001_initial
Create Date: 2026-12-19 01:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_geo_route"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "depots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "village_id",
            sa.Uuid(),
            sa.ForeignKey("villages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("lat", sa.Numeric(9, 6), nullable=False),
        sa.Column("lng", sa.Numeric(9, 6), nullable=False),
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
    op.create_index("ix_depots_village_id", "depots", ["village_id"])

    op.create_table(
        "village_roads",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "village_a_id",
            sa.Uuid(),
            sa.ForeignKey("villages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "village_b_id",
            sa.Uuid(),
            sa.ForeignKey("villages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("distance_km", sa.Numeric(8, 3), nullable=False),
        sa.Column(
            "road_type",
            sa.String(length=30),
            nullable=False,
            server_default="district_road",
        ),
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
        sa.UniqueConstraint("village_a_id", "village_b_id", name="uq_village_roads_pair"),
        sa.CheckConstraint("village_a_id < village_b_id", name="ck_village_roads_canonical_order"),
        sa.CheckConstraint("distance_km > 0", name="ck_village_roads_positive_distance"),
    )
    op.create_index("ix_village_roads_village_a_id", "village_roads", ["village_a_id"])
    op.create_index("ix_village_roads_village_b_id", "village_roads", ["village_b_id"])
    op.create_index("ix_village_roads_is_active", "village_roads", ["is_active"])

    op.create_table(
        "speed_profiles",
        sa.Column("machine_type", sa.String(length=40), primary_key=True),
        sa.Column("speed_kmph", sa.Numeric(6, 2), nullable=False),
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

    op.create_table(
        "geo_settings",
        sa.Column("key", sa.String(length=60), primary_key=True),
        sa.Column("value", postgresql.JSONB(), nullable=False),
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

    op.create_table(
        "travel_times",
        sa.Column("from_village_id", sa.Uuid(), primary_key=True),
        sa.Column("to_village_id", sa.Uuid(), primary_key=True),
        sa.Column("distance_km", sa.Numeric(8, 3), nullable=False),
        sa.Column("base_minutes", sa.Numeric(8, 2), nullable=False),
        sa.Column("path", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("version", sa.Integer(), nullable=False),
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
    op.create_index("ix_travel_times_version", "travel_times", ["version"])

    # Add denormalised village_id to booking_allocations and backfill from booking -> field -> village
    op.add_column("booking_allocations", sa.Column("village_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_booking_allocations_village_id",
        "booking_allocations",
        "villages",
        ["village_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_booking_allocations_village_id", "booking_allocations", ["village_id"])
    op.execute(
        """
        UPDATE booking_allocations ba
        SET village_id = f.village_id
        FROM bookings b
        JOIN fields f ON f.id = b.field_id
        WHERE ba.booking_id = b.id
          AND ba.village_id IS NULL
        """
    )


def downgrade() -> None:
    op.drop_index("ix_booking_allocations_village_id", table_name="booking_allocations")
    op.drop_constraint(
        "fk_booking_allocations_village_id", "booking_allocations", type_="foreignkey"
    )
    op.drop_column("booking_allocations", "village_id")
    op.drop_index("ix_travel_times_version", table_name="travel_times")
    op.drop_table("travel_times")
    op.drop_table("geo_settings")
    op.drop_table("speed_profiles")
    op.drop_index("ix_village_roads_is_active", table_name="village_roads")
    op.drop_index("ix_village_roads_village_b_id", table_name="village_roads")
    op.drop_index("ix_village_roads_village_a_id", table_name="village_roads")
    op.drop_table("village_roads")
    op.drop_index("ix_depots_village_id", table_name="depots")
    op.drop_table("depots")
