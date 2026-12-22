"""add observed graph tables

Revision ID: a8c4e1f2b903
Revises: d006e85fdf05
Create Date: 2026-12-17 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a8c4e1f2b903"
down_revision: str | None = "d006e85fdf05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "observed_unit_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("unit_kind", sa.String(length=32), nullable=False),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("iac_tool", sa.String(length=32), nullable=False),
        sa.Column("iac_version", sa.String(length=64), nullable=True),
        sa.Column("state_lineage", sa.String(length=128), nullable=True),
        sa.Column("state_serial", sa.Integer(), nullable=True),
        sa.Column("compiled_dag_hash", sa.String(length=64), nullable=False),
        sa.Column("block_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("edge_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("managed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("identified_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unidentified_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("data_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("internal_edges", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("captured_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("unit_kind", "unit_id", name="uq_observed_unit_snapshots_unit"),
    )
    op.create_index("ix_observed_unit_snapshots_dag_hash", "observed_unit_snapshots", ["compiled_dag_hash"])

    op.create_table(
        "observed_unit_objects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("unit_kind", sa.String(length=32), nullable=False),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("object_type", sa.Text(), nullable=False),
        sa.Column("identity_source", sa.String(length=64), nullable=False),
        sa.Column("identity_schema_version", sa.Integer(), nullable=True),
        sa.Column("identity_key", sa.Text(), nullable=False),
        sa.Column("identity_hash", sa.String(length=64), nullable=False),
        sa.Column("ref_key_hash", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_observed_unit_objects_unit", "observed_unit_objects", ["unit_kind", "unit_id"])
    op.create_index("ix_observed_unit_objects_hash_mode", "observed_unit_objects", ["identity_hash", "mode"])
    op.create_index("ix_observed_unit_objects_ref_hash_mode", "observed_unit_objects", ["ref_key_hash", "mode"])


def downgrade() -> None:
    op.drop_index("ix_observed_unit_objects_ref_hash_mode", table_name="observed_unit_objects")
    op.drop_index("ix_observed_unit_objects_hash_mode", table_name="observed_unit_objects")
    op.drop_index("ix_observed_unit_objects_unit", table_name="observed_unit_objects")
    op.drop_table("observed_unit_objects")

    op.drop_index("ix_observed_unit_snapshots_dag_hash", table_name="observed_unit_snapshots")
    op.drop_table("observed_unit_snapshots")
