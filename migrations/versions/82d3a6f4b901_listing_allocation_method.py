"""Store the reviewed rental allocation method."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "82d3a6f4b901"
down_revision: str | None = "f1a4b8c2d907"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("allocation_method", sa.String(length=80)))


def downgrade() -> None:
    op.drop_column("listings", "allocation_method")
