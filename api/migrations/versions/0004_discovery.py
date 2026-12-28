"""discovery: discovery runs and inventory items (phase 02d, D.5).

Revision ID: 0004
Revises: 0003

Adds two tables that mirror app/db/inventory.py:
- discovery_runs: one run per (project, idempotency key); status, error code and item count. No message is stored.
- inventory_items: one row per resource per target, with the three D.4 status fields stored separately and the scope
  keys (project, target, account reference, region) on every row.

Runtime grants: sbe_app may read and insert both tables and update them. It is not granted DELETE, so a resource that
disappears from AWS is not deleted; its row keeps the observed_run_id and observed_at of the run that last saw it.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RUN_STATUSES = ("running", "succeeded", "failed", "partial")
RESOURCE_TYPES = ("vpc", "subnet", "security_group", "route_table", "ami", "instance", "instance_profile")
SOURCE_STATUSES = ("ok", "partial", "failed", "not_run", "pending")
DEPLOYMENT_STATUSES = ("deployed", "not_deployed", "unknown", "not_verified", "pending")
OWNERSHIP_STATUSES = ("managed", "unmanaged", "unknown", "not_verified", "pending")
ATTRIBUTES_LIMIT_BYTES = 4096


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    op.create_table(
        "discovery_runs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("account_ref", sa.String(length=120), nullable=False),
        sa.Column("region", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("requested_by", sa.String(length=64), nullable=False),
        sa.Column("item_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_discovery_runs_target"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "idempotency_key", name="uq_discovery_runs_project_key"),
        sa.UniqueConstraint("id", "project_id", name="uq_discovery_runs_id_project"),
        sa.CheckConstraint(
            "(status = 'running' AND finished_at IS NULL) OR (status <> 'running' AND finished_at IS NOT NULL)",
            name="ck_discovery_runs_finished",
        ),
        sa.CheckConstraint("item_count >= 0", name="ck_discovery_runs_item_count"),
        sa.CheckConstraint("kind IN ('aws')", name="ck_discovery_runs_kind"),
        sa.CheckConstraint(f"status IN ({_in_list(RUN_STATUSES)})", name="ck_discovery_runs_status"),
    )
    op.create_index(
        "ix_discovery_runs_project_target_started",
        "discovery_runs",
        ["project_id", "target_id", "started_at"],
    )

    op.create_table(
        "inventory_items",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("account_ref", sa.String(length=120), nullable=False),
        sa.Column("region", sa.String(length=64), nullable=False),
        sa.Column("stack", sa.String(length=200), nullable=True),
        sa.Column("terraform_address", sa.String(length=300), nullable=True),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("identifier", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=True),
        sa.Column("source_status", sa.String(length=16), nullable=False),
        sa.Column("deployment_status", sa.String(length=16), nullable=False),
        sa.Column("ownership_status", sa.String(length=16), nullable=False),
        sa.Column("attributes", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("observed_run_id", sa.Uuid(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_inventory_items_target"
        ),
        sa.ForeignKeyConstraint(
            ["observed_run_id", "project_id"],
            ["discovery_runs.id", "discovery_runs.project_id"],
            name="fk_inventory_items_run",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("target_id", "resource_type", "identifier", name="uq_inventory_items_target_identifier"),
        sa.UniqueConstraint("id", "project_id", name="uq_inventory_items_id_project"),
        sa.CheckConstraint(
            f"pg_column_size(attributes) <= {ATTRIBUTES_LIMIT_BYTES}", name="ck_inventory_items_attributes_size"
        ),
        sa.CheckConstraint(f"resource_type IN ({_in_list(RESOURCE_TYPES)})", name="ck_inventory_items_resource_type"),
        sa.CheckConstraint(f"source_status IN ({_in_list(SOURCE_STATUSES)})", name="ck_inventory_items_source_status"),
        sa.CheckConstraint(
            f"deployment_status IN ({_in_list(DEPLOYMENT_STATUSES)})", name="ck_inventory_items_deployment_status"
        ),
        sa.CheckConstraint(
            f"ownership_status IN ({_in_list(OWNERSHIP_STATUSES)})", name="ck_inventory_items_ownership_status"
        ),
    )
    op.create_index("ix_inventory_items_project_target", "inventory_items", ["project_id", "target_id"])

    # Runtime role grants. The role is created by db/init/10-app-role.sh; in a bare test database it may not exist,
    # and the grants are then skipped (the same pattern as 0002).
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT SELECT, INSERT, UPDATE ON discovery_runs, inventory_items TO sbe_app;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_index("ix_inventory_items_project_target", table_name="inventory_items")
    op.drop_table("inventory_items")
    op.drop_index("ix_discovery_runs_project_target_started", table_name="discovery_runs")
    op.drop_table("discovery_runs")
