"""D.7 rework: configuration-only modify references and the Terraform source revision (phase 02d).

Revision ID: 0004c
Revises: 0004b

Mirrors app/db/inventory.py. A direct reference (deployed, Terraform-managed item) keeps the observed run, as in 0004b.
A configuration-only reference (managed, not_deployed item) has no observed run; it stores the repository, stack,
Terraform address and source revision instead. inventory_items gets a nullable source_revision, filled by the D.3
source persistence when it is wired. 0004b is not edited: it is a separate, already-created revision.

Downgrade: configuration-only references have no observed run, so the 0004b shape cannot hold them. They are removed
before observed_run_id becomes NOT NULL again. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004c"
down_revision: str | None = "0004b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REVISION_PATTERN = "^[0-9a-f]{40}$"


def upgrade() -> None:
    op.add_column("inventory_items", sa.Column("source_revision", sa.String(40), nullable=True))
    op.create_check_constraint(
        "ck_inventory_items_source_revision",
        "inventory_items",
        f"source_revision IS NULL OR source_revision ~ '{REVISION_PATTERN}'",
    )
    op.alter_column("request_inventory_refs", "observed_run_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column(
        "request_inventory_refs",
        sa.Column("reference_mode", sa.String(16), nullable=False, server_default=sa.text("'direct'")),
    )
    op.add_column("request_inventory_refs", sa.Column("repository_ref", sa.String(200), nullable=True))
    op.add_column("request_inventory_refs", sa.Column("stack", sa.String(200), nullable=True))
    op.add_column("request_inventory_refs", sa.Column("terraform_address", sa.String(300), nullable=True))
    op.add_column("request_inventory_refs", sa.Column("source_revision", sa.String(40), nullable=True))
    op.create_check_constraint(
        "ck_request_inventory_refs_reference_mode",
        "request_inventory_refs",
        "reference_mode IN ('direct', 'config_only')",
    )
    op.create_check_constraint(
        "ck_request_inventory_refs_shape",
        "request_inventory_refs",
        "(reference_mode = 'direct' AND observed_run_id IS NOT NULL) OR "
        "(reference_mode = 'config_only' AND observed_run_id IS NULL AND repository_ref IS NOT NULL "
        "AND stack IS NOT NULL AND terraform_address IS NOT NULL "
        f"AND source_revision IS NOT NULL AND source_revision ~ '{REVISION_PATTERN}')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM request_inventory_refs WHERE reference_mode = 'config_only'")
    op.drop_constraint("ck_request_inventory_refs_shape", "request_inventory_refs", type_="check")
    op.drop_constraint("ck_request_inventory_refs_reference_mode", "request_inventory_refs", type_="check")
    op.drop_column("request_inventory_refs", "source_revision")
    op.drop_column("request_inventory_refs", "terraform_address")
    op.drop_column("request_inventory_refs", "stack")
    op.drop_column("request_inventory_refs", "repository_ref")
    op.drop_column("request_inventory_refs", "reference_mode")
    op.alter_column("request_inventory_refs", "observed_run_id", existing_type=sa.Uuid(), nullable=False)
    op.drop_constraint("ck_inventory_items_source_revision", "inventory_items", type_="check")
    op.drop_column("inventory_items", "source_revision")
