"""K02 stack dependency references.

Revision ID: 0020_stack_dependencies
Revises: 0010_lifecycle_records

Adds stack_dependencies so a stack can name one other stack it depends on. The runtime role may SELECT and INSERT
only. No DELETE or UPDATE is granted.

Downgrade drops the table. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_stack_dependencies"
down_revision: str | None = "0010_lifecycle_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "stack_dependencies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("stack_id", sa.Uuid(), nullable=False),
        sa.Column("depends_on_ref", sa.String(length=280), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_stack_dependencies_project"),
        sa.ForeignKeyConstraint(
            ["stack_id", "project_id"],
            ["stacks.id", "stacks.project_id"],
            name="fk_stack_dependencies_stack",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "stack_id", name="uq_stack_dependencies_project_stack"),
        sa.UniqueConstraint("id", "project_id", name="uq_stack_dependencies_id_project"),
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT SELECT, INSERT ON stack_dependencies TO sbe_app;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            REVOKE SELECT, INSERT ON stack_dependencies FROM sbe_app;
          END IF;
        END
        $$;
        """
    )
    op.drop_table("stack_dependencies")
