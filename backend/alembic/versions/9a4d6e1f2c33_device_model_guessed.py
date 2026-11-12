"""device model_guessed

Revision ID: 9a4d6e1f2c33
Revises: 7c1e2a9d4b10
Create Date: 2026-11-12 23:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9a4d6e1f2c33"
down_revision: str | None = "7c1e2a9d4b10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("model_guessed", sa.Boolean(), server_default="false", nullable=False))


def downgrade() -> None:
    op.drop_column("devices", "model_guessed")
