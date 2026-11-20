"""pending excluded reason (store everything, filter later)

Revision ID: b9c3e5f7a142
Revises: a8b2d4e6f031
Create Date: 2026-11-20 21:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b9c3e5f7a142"
down_revision: str | None = "a8b2d4e6f031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("pending_listings", sa.Column("excluded_reason", sa.String(120), nullable=True))


def downgrade() -> None:
    op.drop_column("pending_listings", "excluded_reason")
