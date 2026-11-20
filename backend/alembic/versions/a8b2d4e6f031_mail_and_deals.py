"""processed emails, deals in pending queue

Revision ID: a8b2d4e6f031
Revises: f7a1c3d9e812
Create Date: 2026-11-20 12:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a8b2d4e6f031"
down_revision: str | None = "f7a1c3d9e812"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("pending_listings", sa.Column("deal", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("pending_listings", sa.Column("deal_margin", sa.Float(), nullable=True))
    op.add_column("pending_listings", sa.Column("origin", sa.String(16), server_default="results", nullable=False))
    op.create_table(
        "processed_emails",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("message_id", sa.String(255), nullable=False, unique=True),
        sa.Column("sender", sa.String(255), nullable=False),
        sa.Column("subject", sa.String(500), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("offers", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("new", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deals", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("processed_emails")
    op.drop_column("pending_listings", "origin")
    op.drop_column("pending_listings", "deal_margin")
    op.drop_column("pending_listings", "deal")
