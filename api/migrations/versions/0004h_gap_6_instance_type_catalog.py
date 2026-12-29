"""GAP-6 rework: instance types are a reference catalog, not inventory (owner approval, docs/decisions.md).

Revision ID: 0004h
Revises: 0004g

- Removes instance_type from the resource type CHECK on inventory_items. Rows of that type are removed first, with any
  modify reference that points at them. 0004g is not edited; this revision replaces its constraint.
- Adds instance_type_catalog (one row per region and instance type, current generation only) and
  instance_type_refresh_state (one row per region: last attempt, last success, status, short error code).
  The catalog is not project data, so neither table has a project_id.

Runtime grants: sbe_app may read, insert and update both tables (the refresh upserts). It has no DELETE.

Downgrade drops both tables and restores the 0004g constraint, which includes instance_type. No inventory data is lost
by the downgrade, because the upgrade removed no key pair rows.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004h"
down_revision: str | None = "0004g"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = "ck_inventory_items_resource_type"
TYPES_AFTER_UPGRADE = (
    "vpc",
    "subnet",
    "security_group",
    "route_table",
    "ami",
    "instance",
    "instance_profile",
    "key_pair",
)
TYPES_BEFORE_UPGRADE = (*TYPES_AFTER_UPGRADE, "instance_type")


def _in_list(values: Sequence[str]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    # Literal statements (no interpolation): the removed type is a fixed value in this migration.
    op.execute(
        "DELETE FROM request_inventory_refs WHERE item_id IN "
        "(SELECT id FROM inventory_items WHERE resource_type = 'instance_type')"
    )
    op.execute("DELETE FROM inventory_items WHERE resource_type = 'instance_type'")
    op.drop_constraint(CONSTRAINT, "inventory_items", type_="check")
    op.create_check_constraint(CONSTRAINT, "inventory_items", f"resource_type IN ({_in_list(TYPES_AFTER_UPGRADE)})")

    op.create_table(
        "instance_type_catalog",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("region", sa.String(64), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("family", sa.String(32), nullable=False),
        sa.Column("current_generation", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("stale", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("region", "name", name="uq_instance_type_catalog_region_name"),
        sa.CheckConstraint("char_length(family) BETWEEN 1 AND 32", name="ck_instance_type_catalog_family_len"),
    )
    op.create_index("ix_instance_type_catalog_region_family", "instance_type_catalog", ["region", "family"])

    op.create_table(
        "instance_type_refresh_state",
        sa.Column("region", sa.String(64), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(16), server_default=sa.text("'never'"), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("region"),
        sa.CheckConstraint("status IN ('never', 'fresh', 'stale')", name="ck_instance_type_refresh_state_status"),
    )

    # Runtime role grants (the role is created by db/init/10-app-role.sh; a bare test database may not have it).
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT SELECT, INSERT, UPDATE ON instance_type_catalog, instance_type_refresh_state TO sbe_app;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("instance_type_refresh_state")
    op.drop_index("ix_instance_type_catalog_region_family", table_name="instance_type_catalog")
    op.drop_table("instance_type_catalog")
    op.drop_constraint(CONSTRAINT, "inventory_items", type_="check")
    op.create_check_constraint(CONSTRAINT, "inventory_items", f"resource_type IN ({_in_list(TYPES_BEFORE_UPGRADE)})")
