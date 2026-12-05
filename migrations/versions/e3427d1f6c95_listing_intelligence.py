"""Add match classification and conservative duplicate links."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e3427d1f6c95"
down_revision: str | None = "c20d5e8a7b41"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "listings",
        sa.Column(
            "match_classification", sa.String(16), nullable=False, server_default="unverified"
        ),
    )
    op.add_column("listings", sa.Column("match_score", sa.Integer(), nullable=True))
    op.create_index("ix_listings_match_classification", "listings", ["match_classification"])
    op.add_column(
        "discovery_candidates", sa.Column("imported_listing_id", sa.String(36), nullable=True)
    )
    with op.batch_alter_table("discovery_candidates") as batch:
        batch.create_foreign_key(
            "fk_discovery_imported_listing",
            "listings",
            ["imported_listing_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_table(
        "listing_links",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("listing_id", sa.String(36), nullable=False),
        sa.Column("possible_duplicate_id", sa.String(36), nullable=False),
        sa.Column("pair_key", sa.String(73), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="needs_review"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["listing_id"], ["listings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["possible_duplicate_id"], ["listings.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("pair_key", name="uq_listing_links_pair"),
    )
    op.create_index("ix_listing_links_review", "listing_links", ["status", "confidence"])


def downgrade() -> None:
    op.drop_index("ix_listing_links_review", table_name="listing_links")
    op.drop_table("listing_links")
    with op.batch_alter_table("discovery_candidates") as batch:
        batch.drop_constraint("fk_discovery_imported_listing", type_="foreignkey")
        batch.drop_column("imported_listing_id")
    op.drop_index("ix_listings_match_classification", table_name="listings")
    op.drop_column("listings", "match_score")
    op.drop_column("listings", "match_classification")
