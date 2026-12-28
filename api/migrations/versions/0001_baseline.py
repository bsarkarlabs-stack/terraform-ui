"""Baseline: empty revision that proves the migration pipeline works end to end.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-28

"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # No schema yet. Real tables (projects, targets, requests, approvals, audit_events) come in later revisions.
    pass


def downgrade() -> None:
    pass
