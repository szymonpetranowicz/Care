"""listing viewed_at

Revision ID: c41a7d9e5b20
Revises: b3f0c8e2d711
Create Date: 2026-11-12 23:50:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c41a7d9e5b20"
down_revision: str | None = "b3f0c8e2d711"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("listings", "viewed_at")
