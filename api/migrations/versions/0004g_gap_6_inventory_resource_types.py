"""GAP-6: key pairs and instance types as inventory resource types (architecture review, 29 Dec 2026).

Revision ID: 0004g
Revises: 0004f

The read-only EC2 discovery now reads key pair names (DescribeKeyPairs) and current instance type names
(DescribeInstanceTypes). Their rows need two more values in the resource type CHECK on inventory_items. This revision
replaces that one constraint and changes no data. 0004 and the earlier revisions are not edited.

Downgrade: rows of the two new types cannot be held by the old constraint, so they are removed first, together with any
modify reference that points at them, and then the old constraint comes back. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0004g"
down_revision: str | None = "0004f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = "ck_inventory_items_resource_type"
OLD_TYPES = ("vpc", "subnet", "security_group", "route_table", "ami", "instance", "instance_profile")
NEW_TYPES = (*OLD_TYPES, "key_pair", "instance_type")
NEW_ONLY = ("key_pair", "instance_type")


def _in_list(values: Sequence[str]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.drop_constraint(CONSTRAINT, "inventory_items", type_="check")
    op.create_check_constraint(CONSTRAINT, "inventory_items", f"resource_type IN ({_in_list(NEW_TYPES)})")


def downgrade() -> None:
    # Literal statements (no interpolation): the new types are fixed values in this migration.
    op.execute(
        "DELETE FROM request_inventory_refs WHERE item_id IN "
        "(SELECT id FROM inventory_items WHERE resource_type IN ('key_pair', 'instance_type'))"
    )
    op.execute("DELETE FROM inventory_items WHERE resource_type IN ('key_pair', 'instance_type')")
    op.drop_constraint(CONSTRAINT, "inventory_items", type_="check")
    op.create_check_constraint(CONSTRAINT, "inventory_items", f"resource_type IN ({_in_list(OLD_TYPES)})")
