"""Per-project workspace mode: isolated (default) or worktree.

Revision ID: 0036_project_workspace_mode
Revises: 0035_repository_source_name

Adds projects.workspace_mode with a fixed set of values. Existing projects get 'isolated', which is the behaviour they
already have. Downgrade drops the column. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036_project_workspace_mode"
down_revision: str | None = "0035_repository_source_name"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("workspace_mode", sa.String(length=16), nullable=False, server_default="isolated"),
    )
    op.create_check_constraint(
        "ck_projects_workspace_mode",
        "projects",
        "workspace_mode IN ('isolated', 'worktree')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_projects_workspace_mode", "projects", type_="check")
    op.drop_column("projects", "workspace_mode")
