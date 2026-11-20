"""listing kind (device / part)

Revision ID: f7a1c3d9e812
Revises: e63f9a2b7d45
Create Date: 2026-11-18 12:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f7a1c3d9e812"
down_revision: str | None = "e63f9a2b7d45"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("kind", sa.String(8), server_default="device", nullable=False))
    op.add_column("pending_listings", sa.Column("kind", sa.String(8), server_default="device", nullable=False))


def downgrade() -> None:
    op.drop_column("pending_listings", "kind")
    op.drop_column("listings", "kind")
