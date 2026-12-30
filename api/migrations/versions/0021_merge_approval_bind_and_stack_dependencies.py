"""Merge revision: joins Laptop 1 approval bind (0011) with Laptop 2 stack dependencies (0020).

Revision ID: 0021_merge_approval_bind_and_stack_dependencies
Revises: 0011_approval_session_bind, 0020_stack_dependencies

Laptop 2 revision 0020 was cut from 0010 before Laptop 1 added 0011. This revision has no schema
change. It only makes the chain a single head again. No applied revision is edited.

Downgrade: no-op. Downgrading to 0011 or 0020 keeps both branches of the history.
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "0021_merge_approval_bind_and_stack_dependencies"
down_revision: str | tuple[str, ...] | None = (
    "0011_approval_session_bind",
    "0020_stack_dependencies",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """No schema change: this revision only joins two heads."""


def downgrade() -> None:
    """No schema change to reverse."""
