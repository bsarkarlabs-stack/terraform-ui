"""request_inventory_refs: a modify request references an inventory item (phase 02d, D.7).

Revision ID: 0004b
Revises: 0004a

Mirrors app/db/inventory.py. One row per modify request (unique request, project). The row holds the item, the target
and the discovery run that observed the item, all in the same project, enforced by composite foreign keys.

Runtime grants: sbe_app may read and insert. It is not granted UPDATE or DELETE, so a reference is a fixed record.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004b"
down_revision: str | None = "0004a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "request_inventory_refs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("observed_run_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["request_id", "project_id"],
            ["requests.id", "requests.project_id"],
            name="fk_request_inventory_refs_request",
        ),
        sa.ForeignKeyConstraint(
            ["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_request_inventory_refs_target"
        ),
        sa.ForeignKeyConstraint(
            ["item_id", "project_id"],
            ["inventory_items.id", "inventory_items.project_id"],
            name="fk_request_inventory_refs_item",
        ),
        sa.ForeignKeyConstraint(
            ["observed_run_id", "project_id"],
            ["discovery_runs.id", "discovery_runs.project_id"],
            name="fk_request_inventory_refs_run",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("request_id", "project_id", name="uq_request_inventory_refs_request"),
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT SELECT, INSERT ON request_inventory_refs TO sbe_app;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("request_inventory_refs")
