"""Add application follow-up scheduling."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f1a4b8c2d907"
down_revision: str | None = "e3427d1f6c95"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("applications", sa.Column("follow_up_at", sa.DateTime(timezone=True)))
    op.create_index("ix_applications_follow_up", "applications", ["follow_up_at"])


def downgrade() -> None:
    op.drop_index("ix_applications_follow_up", table_name="applications")
    op.drop_column("applications", "follow_up_at")
