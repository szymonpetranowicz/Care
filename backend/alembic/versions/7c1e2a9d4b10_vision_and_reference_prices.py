"""vision results and reference prices

Revision ID: 7c1e2a9d4b10
Revises: 33668aab6c50
Create Date: 2026-11-12 22:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7c1e2a9d4b10"
down_revision: str | None = "33668aab6c50"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("vision", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_table(
        "reference_prices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("model_key", sa.String(64), nullable=False),
        sa.Column("url", sa.Text(), nullable=True, unique=True),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("price_pln", sa.Float(), nullable=False),
        sa.Column("ram_gb", sa.Integer(), nullable=True),
        sa.Column("storage_gb", sa.Integer(), nullable=True),
        sa.Column("base_price_pln", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_reference_prices_model_key", "reference_prices", ["model_key"])


def downgrade() -> None:
    op.drop_index("ix_reference_prices_model_key", table_name="reference_prices")
    op.drop_table("reference_prices")
    op.drop_column("listings", "vision")
