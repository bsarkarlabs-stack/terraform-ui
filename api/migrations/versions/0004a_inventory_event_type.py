"""platform_events may record `inventory.updated` (phase 02d, D.8).

Revision ID: 0004a
Revises: 0004

The event type CHECK constraint is replaced with one built from the full EVENT_TYPES tuple in app/db/schema.py.

Downgrade: platform_events is append-only (a trigger rejects UPDATE and DELETE), so rows that already exist cannot be
removed. The old tuple is therefore re-added as NOT VALID: it is enforced for every new row (so `inventory.updated`
can no longer be written), and the history already recorded stays as it is. Nothing is deleted or rewritten.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0004a"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = "ck_platform_events_event_type"

EVENT_TYPES_BEFORE = (
    "request.created",
    "request.claimed",
    "request.progress",
    "request.diff_submitted",
    "request.released",
    "request.failed",
    "request.retry_queued",
    "job.created",
    "attempt.started",
    "attempt.finished",
    "lease.expired",
    "agent.connected",
    "agent.closed",
    "agent.lost",
)
EVENT_TYPES_AFTER = (*EVENT_TYPES_BEFORE, "inventory.updated")


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    op.drop_constraint(CONSTRAINT, "platform_events", type_="check")
    op.create_check_constraint(CONSTRAINT, "platform_events", f"event_type IN ({_in_list(EVENT_TYPES_AFTER)})")


def downgrade() -> None:
    op.drop_constraint(CONSTRAINT, "platform_events", type_="check")
    op.execute(
        f"ALTER TABLE platform_events ADD CONSTRAINT {CONSTRAINT} "
        f"CHECK (event_type IN ({_in_list(EVENT_TYPES_BEFORE)})) NOT VALID"
    )
