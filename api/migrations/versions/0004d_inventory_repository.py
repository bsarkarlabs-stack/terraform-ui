"""D.3 persistence: the repository connection of a Terraform-defined inventory item (phase 02d).

Revision ID: 0004d
Revises: 0004c

Mirrors app/db/inventory.py. inventory_items gets repository_connection_id, the repository connection of the stack that
defines the item. A composite foreign key keeps it inside the item's project. The column is nullable: AWS-only items
and items whose stack has no repository connection have no value. Nothing else changes.

Downgrade: the column is dropped. Items keep their other stored fields.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004d"
down_revision: str | None = "0004c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("inventory_items", sa.Column("repository_connection_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_inventory_items_repository",
        "inventory_items",
        "repository_connections",
        ["repository_connection_id", "project_id"],
        ["id", "project_id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_inventory_items_repository", "inventory_items", type_="foreignkey")
    op.drop_column("inventory_items", "repository_connection_id")
