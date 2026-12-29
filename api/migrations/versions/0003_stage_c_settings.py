"""stage_c_settings: platform admin flag, project description and policy label (Stage C, C.2 and C.7).

Revision ID: 0003
Revises: 0002

Adds only what Stage C needs:
- users.platform_admin: only a platform admin may create projects. Not assignable through any API route; it is set
  by the owner (seed, local) or by a migration.
- projects.description and projects.policy_label: non-secret project settings edited by project admins.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("platform_admin", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "projects",
        sa.Column("description", sa.String(length=500), server_default="", nullable=False),
    )
    op.add_column(
        "projects",
        sa.Column("policy_label", sa.String(length=64), server_default="standard", nullable=False),
    )
    op.create_check_constraint(
        "ck_projects_policy_label_len",
        "projects",
        "char_length(policy_label) BETWEEN 1 AND 64",
    )


def downgrade() -> None:
    op.drop_constraint("ck_projects_policy_label_len", "projects", type_="check")
    op.drop_column("projects", "policy_label")
    op.drop_column("projects", "description")
    op.drop_column("users", "platform_admin")
