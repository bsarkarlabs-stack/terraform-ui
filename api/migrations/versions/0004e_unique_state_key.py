"""GAP-4: a state key reference is unique per project (architecture review, 29 Dec 2026).

Revision ID: 0004e
Revises: 0004c

Adds UNIQUE (project_id, state_key_ref) on stacks, so two stacks of one project cannot point at the same Terraform
state key. A NULL state key is not constrained (PostgreSQL treats NULLs as distinct), so stacks without a state key
are unaffected. Mirrors app/db/schema.py. 0004c is not edited: it is an already-created revision.

Downgrade: drops the constraint only. No data is changed.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0004e"
down_revision: str | None = "0004c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint("uq_stacks_project_state_key", "stacks", ["project_id", "state_key_ref"])


def downgrade() -> None:
    op.drop_constraint("uq_stacks_project_state_key", "stacks", type_="unique")
