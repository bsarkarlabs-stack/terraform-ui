"""Repository connection to a named local source (D6): one name from the operator's source registry, never a path.

Revision ID: 0035_repository_source_name
Revises: 0034_feature_branch_names

Adds repository_connections.source_name (nullable) with a name rule. Existing connections keep no name and stay not
configured, as before. Downgrade drops the column. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035_repository_source_name"
down_revision: str | None = "0034_feature_branch_names"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("repository_connections", sa.Column("source_name", sa.String(length=63), nullable=True))
    op.create_check_constraint(
        "ck_repository_connections_source_name",
        "repository_connections",
        "source_name IS NULL OR source_name ~ '^[a-z0-9][a-z0-9-]{0,62}$'",
    )


def downgrade() -> None:
    op.drop_constraint("ck_repository_connections_source_name", "repository_connections", type_="check")
    op.drop_column("repository_connections", "source_name")
