"""reference price origin

Revision ID: e63f9a2b7d45
Revises: d52e8f1a6c34
Create Date: 2026-11-13 01:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e63f9a2b7d45"
down_revision: str | None = "d52e8f1a6c34"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "reference_prices", sa.Column("origin", sa.String(16), server_default="manual", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("reference_prices", "origin")
