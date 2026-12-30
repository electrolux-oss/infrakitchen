"""add template policy_restricted

Revision ID: c4f8a91e2b3d
Revises: 90cb3468e804
Create Date: 2026-12-30 14:55:00.000000

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4f8a91e2b3d"
down_revision: str | None = "90cb3468e804"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "templates",
        sa.Column("policy_restricted", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("templates", "policy_restricted")
