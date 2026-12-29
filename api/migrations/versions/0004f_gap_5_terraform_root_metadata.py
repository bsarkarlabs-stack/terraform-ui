"""GAP-5: Terraform root metadata at discovery (architecture review, 29 Dec 2026).

Revision ID: 0004f
Revises: 0004e

Adds terraform_roots, which mirrors app/db/inventory.py: one row per (project, target, root stack) with the Terraform
version constraint, the provider names and version constraints, the presence (not the content) of the lock file, and
the source revision. Each discovery run that reads the source refreshes the rows through an upsert.

Runtime grants: sbe_app may read, insert and update the table (upsert). It has no DELETE. A root that disappears from
the source keeps its last row, with the observed_run_id of the run that last saw it.

Downgrade drops the table. No other table is changed.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004f"
down_revision: str | None = "0004e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SOURCE_REVISION_PATTERN = "^[0-9a-f]{40}$"


def upgrade() -> None:
    op.create_table(
        "terraform_roots",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("stack", sa.String(200), nullable=False),
        sa.Column("required_version", sa.String(64), nullable=True),
        sa.Column(
            "providers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("lock_file_present", sa.Boolean(), nullable=False),
        sa.Column("source_revision", sa.String(40), nullable=True),
        sa.Column("observed_run_id", sa.Uuid(), nullable=False),
        sa.Column(
            "observed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_terraform_roots_project", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["target_id", "project_id"],
            ["targets.id", "targets.project_id"],
            name="fk_terraform_roots_target",
        ),
        sa.ForeignKeyConstraint(
            ["observed_run_id", "project_id"],
            ["discovery_runs.id", "discovery_runs.project_id"],
            name="fk_terraform_roots_run",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "target_id", "stack", name="uq_terraform_roots_target_stack"),
        sa.CheckConstraint("jsonb_typeof(providers) = 'array'", name="ck_terraform_roots_providers_array"),
        sa.CheckConstraint("pg_column_size(providers) <= 16384", name="ck_terraform_roots_providers_size"),
        sa.CheckConstraint(
            f"source_revision IS NULL OR source_revision ~ '{SOURCE_REVISION_PATTERN}'",
            name="ck_terraform_roots_source_revision",
        ),
    )
    # Runtime role grants. The role is created by db/init/10-app-role.sh; in a bare test database it may not exist,
    # and the grants are then skipped (the same pattern as 0002 and 0004).
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT SELECT, INSERT, UPDATE ON terraform_roots TO sbe_app;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("terraform_roots")
