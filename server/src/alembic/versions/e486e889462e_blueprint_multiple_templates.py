"""blueprint multiple templates

Revision ID: e486e889462e
Revises: 1b4875b77c6e
Create Date: 2026-12-16 21:40:29.565750

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e486e889462e"
down_revision: str | None = "1b4875b77c6e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # A template may have several nodes in a blueprint: the primary key moves from
    # (blueprint_id, template_id) to a new id column
    op.add_column(
        "blueprint_templates",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
    )
    op.alter_column("blueprint_templates", "id", server_default=None)
    op.drop_constraint("blueprint_templates_pkey", "blueprint_templates", type_="primary")
    op.create_primary_key("blueprint_templates_pkey", "blueprint_templates", ["id"])

    # Existing nodes are the first copy of their template, whose node id is the template id
    op.add_column("blueprint_templates", sa.Column("node_id", sa.UUID(), nullable=True))
    op.execute("UPDATE blueprint_templates SET node_id = template_id")
    op.alter_column("blueprint_templates", "node_id", nullable=False)
    op.create_index(
        "ix_blueprint_templates_blueprint_id_node_id", "blueprint_templates", ["blueprint_id", "node_id"], unique=True
    )

    op.add_column("blueprint_templates", sa.Column("label", sa.String(), nullable=True))

    op.add_column("workflow_steps", sa.Column("node_id", sa.UUID(), nullable=True))
    op.add_column("workflow_steps", sa.Column("node_label", sa.String(), nullable=True))
    op.add_column("workflow_steps", sa.Column("resource_name", sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("workflow_steps", "resource_name")
    op.drop_column("workflow_steps", "node_label")
    op.drop_column("workflow_steps", "node_id")

    op.drop_column("blueprint_templates", "label")

    # The old primary key allows one node per template: further copies are dropped
    op.drop_index("ix_blueprint_templates_blueprint_id_node_id", table_name="blueprint_templates")
    op.execute("DELETE FROM blueprint_templates WHERE node_id <> template_id")
    op.drop_column("blueprint_templates", "node_id")
    op.drop_constraint("blueprint_templates_pkey", "blueprint_templates", type_="primary")
    op.create_primary_key("blueprint_templates_pkey", "blueprint_templates", ["blueprint_id", "template_id"])
    op.drop_column("blueprint_templates", "id")
