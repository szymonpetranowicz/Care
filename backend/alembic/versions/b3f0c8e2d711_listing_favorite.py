"""listing favorite

Revision ID: b3f0c8e2d711
Revises: 9a4d6e1f2c33
Create Date: 2026-11-12 23:30:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b3f0c8e2d711"
down_revision: str | None = "9a4d6e1f2c33"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("favorite", sa.Boolean(), server_default="false", nullable=False))


def downgrade() -> None:
    op.drop_column("listings", "favorite")
