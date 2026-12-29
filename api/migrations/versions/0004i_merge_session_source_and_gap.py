"""Merge revision: joins the closure chain (0004d, agent_sessions.source) with the GAP chain (0004h).

Revision ID: 0004i
Revises: 0004d, 0004h

The architecture-gap branch was cut before 0004d existed, so 0004e (GAP-4) was built on 0004c. This revision has no
schema change. It only makes the chain a single head again. No applied revision is edited.

Downgrade: no-op. Downgrading to 0004d or 0004h keeps both branches of the history.
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "0004i"
down_revision: str | tuple[str, ...] | None = ("0004d", "0004h")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """No schema change: this revision only joins two heads."""


def downgrade() -> None:
    """No schema change to reverse."""
