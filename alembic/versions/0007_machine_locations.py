"""Add machine location fields and operator home village.

Revision ID: 0007_machine_locations
Revises: 0006_geo_static
Create Date: 2026-12-19 15:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_machine_locations"
down_revision: str | None = "0006_geo_static"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "machines",
        sa.Column("current_village_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column("machines", sa.Column("location_note", sa.Text(), nullable=True))
    op.add_column(
        "machines",
        sa.Column("location_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_machines_current_village_id",
        "machines",
        "villages",
        ["current_village_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_machines_current_village_id", "machines", ["current_village_id"])

    op.execute(
        """
        UPDATE machines
        SET current_village_id = COALESCE(
            (SELECT id FROM villages WHERE is_depot = true ORDER BY name ASC LIMIT 1),
            (SELECT id FROM villages ORDER BY name ASC LIMIT 1)
        ),
        location_updated_at = COALESCE(location_updated_at, now())
        WHERE current_village_id IS NULL
        """
    )

    op.alter_column("machines", "current_village_id", nullable=False)

    op.add_column(
        "operators",
        sa.Column("home_village_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_operators_home_village_id",
        "operators",
        "villages",
        ["home_village_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_operators_home_village_id", "operators", ["home_village_id"])


def downgrade() -> None:
    op.drop_index("ix_operators_home_village_id", table_name="operators")
    op.drop_constraint("fk_operators_home_village_id", "operators", type_="foreignkey")
    op.drop_column("operators", "home_village_id")

    op.drop_index("ix_machines_current_village_id", table_name="machines")
    op.drop_constraint("fk_machines_current_village_id", "machines", type_="foreignkey")
    op.drop_column("machines", "location_updated_at")
    op.drop_column("machines", "location_note")
    op.drop_column("machines", "current_village_id")
