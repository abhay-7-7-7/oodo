"""Add FieldProof append-only evidence/record/event/anchor tables and triggers.

Revision ID: 0008_fieldproof
Revises: 0007_machine_locations
Create Date: 2026-12-19 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_fieldproof"
down_revision: str | None = "0007_machine_locations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "evidence_files",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(length=30), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("mime", sa.String(length=100), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("gps_lat", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("gps_lng", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("gps_accuracy_m", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("captured_at_client", sa.DateTime(timezone=True), nullable=True),
        sa.Column("uploaded_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duplicate_of_evidence_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["duplicate_of_evidence_id"], ["evidence_files.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evidence_files_job_id", "evidence_files", ["job_id"])
    op.create_index("ix_evidence_files_category", "evidence_files", ["category"])
    op.create_index("ix_evidence_files_sha256", "evidence_files", ["sha256"])

    op.create_table(
        "job_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("recorded_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("recorded_by_role", sa.String(length=30), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("client_recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("client_record_id", sa.String(length=120), nullable=True),
        sa.Column("start_meter", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("end_meter", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("area_acres", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("boundary_points", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("gps_start", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("gps_end", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("evidence_ids", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("supersedes_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("flags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("derived", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("prev_hash", sa.String(length=64), nullable=False),
        sa.Column("hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supersedes_id"], ["job_records.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "version", name="uq_job_records_job_version"),
    )
    op.create_index("ix_job_records_job_id", "job_records", ["job_id"])
    op.create_index(
        "uq_job_records_client_record_id",
        "job_records",
        ["job_id", "client_record_id"],
        unique=True,
        postgresql_where=sa.text("client_record_id IS NOT NULL"),
    )

    op.create_table(
        "job_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(length=30), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("client_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("record_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("prev_hash", sa.String(length=64), nullable=False),
        sa.Column("hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["record_id"], ["job_records.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "seq", name="uq_job_events_job_seq"),
    )
    op.create_index("ix_job_events_job_id", "job_events", ["job_id"])
    op.create_index("ix_job_events_event_type", "job_events", ["event_type"])
    op.create_index("ix_job_events_record_id", "job_events", ["record_id"])

    op.create_table(
        "fieldproof_anchors",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("merkle_root", sa.String(length=64), nullable=False),
        sa.Column("leaf_count", sa.Integer(), nullable=False),
        sa.Column("leaves", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("date"),
    )

    op.create_table(
        "fieldproof_settings",
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("key"),
    )

    op.add_column("jobs", sa.Column("current_record_id", sa.Uuid(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_jobs_current_record",
        "jobs",
        "job_records",
        ["current_record_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_jobs_current_record_id", "jobs", ["current_record_id"])

    op.add_column("invoices", sa.Column("fieldproof_record_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("invoices", sa.Column("calc_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("invoices", sa.Column("replaced_by_invoice_id", sa.Uuid(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_invoices_fp_record",
        "invoices",
        "job_records",
        ["fieldproof_record_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_invoices_replaced_by",
        "invoices",
        "invoices",
        ["replaced_by_invoice_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_invoices_fieldproof_record_id", "invoices", ["fieldproof_record_id"])

    # Immutability triggers (BEFORE UPDATE OR DELETE) on all append-only FieldProof tables
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_fieldproof_immutable()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'FieldProof table % is append-only; % is forbidden', TG_TABLE_NAME, TG_OP;
        END;
        $$;
        """
    )
    for tbl in ("evidence_files", "job_records", "job_events", "fieldproof_anchors"):
        op.execute(
            f"""
            CREATE TRIGGER trg_{tbl}_immutable
            BEFORE UPDATE OR DELETE ON {tbl}
            FOR EACH ROW
            EXECUTE FUNCTION fn_fieldproof_immutable();
            """
        )

    for tbl in (
        "evidence_files",
        "job_records",
        "job_events",
        "fieldproof_anchors",
        "fieldproof_settings",
    ):
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")


def downgrade() -> None:
    for tbl in ("fieldproof_anchors", "job_events", "job_records", "evidence_files"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{tbl}_immutable ON {tbl};")
    op.execute("DROP FUNCTION IF EXISTS fn_fieldproof_immutable();")

    op.drop_index("ix_invoices_fieldproof_record_id", table_name="invoices")
    op.drop_constraint("fk_invoices_replaced_by", "invoices", type_="foreignkey")
    op.drop_constraint("fk_invoices_fp_record", "invoices", type_="foreignkey")
    op.drop_column("invoices", "replaced_by_invoice_id")
    op.drop_column("invoices", "calc_breakdown")
    op.drop_column("invoices", "fieldproof_record_id")

    op.drop_index("ix_jobs_current_record_id", table_name="jobs")
    op.drop_constraint("fk_jobs_current_record", "jobs", type_="foreignkey")
    op.drop_column("jobs", "current_record_id")

    op.drop_table("fieldproof_settings")
    op.drop_table("fieldproof_anchors")
    op.drop_index("ix_job_events_record_id", table_name="job_events")
    op.drop_index("ix_job_events_event_type", table_name="job_events")
    op.drop_index("ix_job_events_job_id", table_name="job_events")
    op.drop_table("job_events")
    op.drop_index("uq_job_records_client_record_id", table_name="job_records")
    op.drop_index("ix_job_records_job_id", table_name="job_records")
    op.drop_table("job_records")
    op.drop_index("ix_evidence_files_sha256", table_name="evidence_files")
    op.drop_index("ix_evidence_files_category", table_name="evidence_files")
    op.drop_index("ix_evidence_files_job_id", table_name="evidence_files")
    op.drop_table("evidence_files")
