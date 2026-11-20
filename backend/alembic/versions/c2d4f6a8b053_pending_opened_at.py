"""pending opened_at

Revision ID: c2d4f6a8b053
Revises: b9c3e5f7a142
Create Date: 2026-11-21 10:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c2d4f6a8b053"
down_revision: str | None = "b9c3e5f7a142"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("pending_listings", sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("pending_listings", "opened_at")
