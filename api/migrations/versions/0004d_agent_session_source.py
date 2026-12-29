"""agent_sessions.source: where a session came from (Stage C, A9 and C9-4).

Revision ID: 0004d
Revises: 0004c

Adds one column, agent_sessions.source, with the values dashboard, cursor_manual and simulated_agent. The Integrations
page shows the "Simulated agent (test client)" label only for simulated_agent. The value is set when the session is
registered (the MCP claim path), never from the agent name. The agents table is not changed.

Existing sessions get cursor_manual. The owner rule is that a real Cursor is never labelled as simulated, and the
history cannot say which sessions came from the test client. Nothing is deleted or rewritten. The model in
app/db/schema.py has the same default. 0004c is not edited.

Downgrade: removes the check and the column. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004d"
down_revision: str | None = "0004c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECK = "ck_agent_sessions_source"


def upgrade() -> None:
    op.add_column(
        "agent_sessions",
        sa.Column("source", sa.String(24), nullable=False, server_default=sa.text("'cursor_manual'")),
    )
    op.create_check_constraint(
        CHECK,
        "agent_sessions",
        "source IN ('dashboard', 'cursor_manual', 'simulated_agent')",
    )


def downgrade() -> None:
    op.drop_constraint(CHECK, "agent_sessions", type_="check")
    op.drop_column("agent_sessions", "source")
