"""Stage E (E.0 E0-3, E.12): agent enrollment codes and agent session expiry and revocation.

Revision ID: 0005_stage_e_cursor
Revises: 0004i

Creates agent_enrollments: one row per enrollment code. Only the SHA-256 digest of the code is stored (code_digest).
A code is bound to one project, is single use (used_at and used_by_agent_session_id are set together) and expires.

Adds to agent_sessions: expires_at (NOT NULL; existing rows get created_at + 12 hours, and new rows get the
application value from SBE_AGENT_SESSION_HOURS), revoked_at and revoked_reason (both set together, or both NULL).

Not in this revision (later E tasks): job_attempts.base_ref and job_attempts.base_commit_sha (E.13), and new event
types. The event_type CHECK is not changed here.

Runtime grants: sbe_app may read, insert and update agent_enrollments. It has no DELETE. The grants are skipped in a
bare test database that has no sbe_app role (the same pattern as 0002 to 0004h).

Downgrade: drops agent_enrollments (its rows are lost) and the three agent_sessions columns. Only the owner role
runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_stage_e_cursor"
down_revision: str | None = "0004i"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REVOKED_PAIR = "ck_agent_sessions_revoked_pair"


def upgrade() -> None:
    op.create_table(
        "agent_enrollments",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "project_id",
            sa.Uuid(),
            sa.ForeignKey("projects.id", ondelete="RESTRICT", name="fk_agent_enrollments_project"),
            nullable=False,
        ),
        sa.Column("code_digest", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT", name="fk_agent_enrollments_user"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_by_agent_session_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["used_by_agent_session_id", "project_id"],
            ["agent_sessions.id", "agent_sessions.project_id"],
            name="fk_agent_enrollments_session_project",
        ),
        sa.CheckConstraint("char_length(code_digest) = 64", name="ck_agent_enrollments_digest_len"),
        sa.CheckConstraint(
            "(used_at IS NULL) = (used_by_agent_session_id IS NULL)", name="ck_agent_enrollments_used_pair"
        ),
    )
    op.create_index("ix_agent_enrollments_project", "agent_enrollments", ["project_id", "created_at"])

    # agent_sessions: expiry first nullable, backfilled, then NOT NULL with the 12-hour default (the application
    # sets the configured value on every insert; the default is only a safety net).
    op.add_column("agent_sessions", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE agent_sessions SET expires_at = created_at + interval '12 hours' WHERE expires_at IS NULL")
    op.alter_column(
        "agent_sessions", "expires_at", nullable=False, server_default=sa.text("now() + interval '12 hours'")
    )
    op.add_column("agent_sessions", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("agent_sessions", sa.Column("revoked_reason", sa.String(120), nullable=True))
    op.create_check_constraint(REVOKED_PAIR, "agent_sessions", "(revoked_at IS NULL) = (revoked_reason IS NULL)")

    # Runtime role grants (skipped when the role does not exist, as in 0002 to 0004h).
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT SELECT, INSERT, UPDATE ON agent_enrollments TO sbe_app;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_constraint(REVOKED_PAIR, "agent_sessions", type_="check")
    op.drop_column("agent_sessions", "revoked_reason")
    op.drop_column("agent_sessions", "revoked_at")
    op.drop_column("agent_sessions", "expires_at")
    op.drop_index("ix_agent_enrollments_project", table_name="agent_enrollments")
    op.drop_table("agent_enrollments")
