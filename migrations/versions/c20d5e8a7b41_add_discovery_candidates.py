"""Add user-submitted discovery candidates."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c20d5e8a7b41"
down_revision: str | None = "b7613a2f9c10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "discovery_candidates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=250), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("classification", sa.String(length=40), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("original_url", sa.String(length=2048), nullable=True),
        sa.Column("pasted_text", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_discovery_candidates_submitted",
        "discovery_candidates",
        ["submitted_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_discovery_candidates_submitted", table_name="discovery_candidates")
    op.drop_table("discovery_candidates")
