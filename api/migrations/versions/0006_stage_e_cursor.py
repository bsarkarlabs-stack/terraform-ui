"""Stage E (E.0 E0-4): agent session credential digest.

Revision ID: 0006_stage_e_cursor
Revises: 0005_stage_e_cursor

Adds to agent_sessions: credential_digest (String(64), nullable), a partial unique index on it (only rows that have a
digest are indexed) and the check constraint ck_agent_sessions_digest (a digest is NULL or exactly 64 characters).
A session opened by registration gets a SHA-256 digest of its credential. The plain value is shown once and never
stored. Sessions created by claims in Stage B keep a NULL digest and cannot pass the session check.

Not in this revision: agent_enrollments, agent_sessions.expires_at, agent_sessions.revoked_at and
agent_sessions.revoked_reason. Revision 0005_stage_e_cursor already creates or adds them, so this revision does not
add them again.

Downgrade: drops the index, the check constraint and the credential_digest column. The digests are lost. Only the owner
role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_stage_e_cursor"
down_revision: str | None = "0005_stage_e_cursor"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DIGEST_CHECK = "ck_agent_sessions_digest"
CREDENTIAL_INDEX = "uq_agent_sessions_credential"


def upgrade() -> None:
    op.add_column("agent_sessions", sa.Column("credential_digest", sa.String(64), nullable=True))
    op.create_check_constraint(
        DIGEST_CHECK,
        "agent_sessions",
        "credential_digest IS NULL OR char_length(credential_digest) = 64",
    )
    op.create_index(
        CREDENTIAL_INDEX,
        "agent_sessions",
        ["credential_digest"],
        unique=True,
        postgresql_where=sa.text("credential_digest IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(CREDENTIAL_INDEX, table_name="agent_sessions")
    op.drop_constraint(DIGEST_CHECK, "agent_sessions", type_="check")
    op.drop_column("agent_sessions", "credential_digest")
