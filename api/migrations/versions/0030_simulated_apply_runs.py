"""G03 simulated apply run tables.

Revision ID: 0030_simulated_apply_runs
Revises: 0021_merge_bind_stack_deps

Adds apply_operations and apply_events for the simulated serialized apply (G03). Simulated only. The tables hold ids,
statuses, fixed reasons, the plan digest (a hash, never plan content), the commit, the backend, run ids and integer
summaries. No plan content, state value or secret is stored.

Revision 0022-0029 are left free: 0013-0019 belong to G02, and 0020-0029 to the I02 database range.
Downgrade drops both tables. Only the owner role runs migrations. Runtime grants are a separate reviewed change.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030_simulated_apply_runs"
down_revision: str | None = "0021_merge_bind_stack_deps"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "apply_operations",
        sa.Column("operation_id", sa.String(32), primary_key=True),
        sa.Column("project_slug", sa.String(64), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("state_key", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("plan_digest", sa.String(64), nullable=False),
        sa.Column("source_sha", sa.String(40), nullable=False),
        sa.Column("backend", sa.String(128), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("approval_id", sa.String(64), nullable=True),
        sa.Column("last_event_seq", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_apply_operations_project", "apply_operations", ["project_slug", "operation_id"])
    op.create_index("ix_apply_operations_state", "apply_operations", ["state_key", "status"])
    op.create_table(
        "apply_events",
        sa.Column("seq", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("operation_id", sa.String(32), sa.ForeignKey("apply_operations.operation_id"), nullable=True),
        sa.Column("state_key", sa.String(128), nullable=True),
        sa.Column("event", sa.String(40), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(64), nullable=True),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_apply_events_operation", "apply_events", ["operation_id", "seq"])


def downgrade() -> None:
    op.drop_index("ix_apply_events_operation", table_name="apply_events")
    op.drop_table("apply_events")
    op.drop_index("ix_apply_operations_state", table_name="apply_operations")
    op.drop_index("ix_apply_operations_project", table_name="apply_operations")
    op.drop_table("apply_operations")
