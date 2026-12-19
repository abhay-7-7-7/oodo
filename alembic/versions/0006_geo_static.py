"""Add villages.is_depot and village_roads condition_factor / note.

Revision ID: 0006_geo_static
Revises: 0005_fairqueue
Create Date: 2026-12-19 03:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_geo_static"
down_revision: str | None = "0005_fairqueue"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "villages",
        sa.Column("is_depot", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_villages_is_depot", "villages", ["is_depot"])

    op.add_column(
        "village_roads",
        sa.Column(
            "condition_factor",
            sa.Numeric(6, 3),
            nullable=False,
            server_default="1.000",
        ),
    )
    op.create_check_constraint(
        "ck_village_roads_condition_factor",
        "village_roads",
        "condition_factor >= 1",
    )
    op.add_column("village_roads", sa.Column("note", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("village_roads", "note")
    op.drop_constraint("ck_village_roads_condition_factor", "village_roads", type_="check")
    op.drop_column("village_roads", "condition_factor")
    op.drop_index("ix_villages_is_depot", table_name="villages")
    op.drop_column("villages", "is_depot")
