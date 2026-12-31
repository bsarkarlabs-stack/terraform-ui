"""MCP project access: a per-project switch set by a project admin.

Revision ID: 0031_mcp_project_access
Revises: 0030_simulated_apply_runs

Adds projects.mcp_enabled (boolean, default false). A new project stays unauthorized for the MCP server until a project
admin turns it on in the dashboard. No environment variable or compose file is needed per project.
Downgrade drops the column. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031_mcp_project_access"
down_revision: str | None = "0030_simulated_apply_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("mcp_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("projects", "mcp_enabled")
