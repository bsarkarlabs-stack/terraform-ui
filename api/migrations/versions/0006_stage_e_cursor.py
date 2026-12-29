"""Stage E: agent session credentials, session expiry and revocation, and enrollment codes (phase 02e).

Revision ID: 0006_stage_e
Revises: 0005_stage_e_cursor

Mirrors app/db/schema.py. A session opened by registration gets a SHA-256 credential digest (the plain value is shown
once and never stored), an expiry and, when an admin revokes it, a revoked_reason. Enrollment codes are single-use,
project-bound and stored as digests only. Sessions created by claims in Stage B keep a NULL digest and cannot pass
the session check. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_stage_e"
down_revision: str | None = "0005_stage_e_cursor"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("agent_sessions", sa.Column("credential_digest", sa.String(64), nullable=True))
    op.add_column("agent_sessions", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("agent_sessions", sa.Column("revoked_reason", sa.String(64), nullable=True))
    op.create_check_constraint(
        "ck_agent_sessions_digest",
        "agent_sessions",
        "credential_digest IS NULL OR char_length(credential_digest) = 64",
    )
    op.create_check_constraint(
        "ck_agent_sessions_revoked_closed",
        "agent_sessions",
        "revoked_reason IS NULL OR status = 'closed'",
    )
    op.create_index(
        "uq_agent_sessions_credential",
        "agent_sessions",
        ["credential_digest"],
        unique=True,
        postgresql_where=sa.text("credential_digest IS NOT NULL"),
    )
    op.create_table(
        "agent_enrollment_codes",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("code_digest", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("code_digest", name="uq_agent_enrollment_digest"),
        sa.CheckConstraint("char_length(code_digest) = 64", name="ck_agent_enrollment_digest_len"),
    )
    # Runtime role grants, skipped when the role does not exist (bare test database), as in 0004.
    # Enrollment codes are read, created and marked used. They are never deleted by the runtime role.
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT SELECT, INSERT, UPDATE ON agent_enrollment_codes TO sbe_app;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    # Session credentials and enrollment codes cannot be kept in the Stage D shape. The table goes first.
    op.drop_table("agent_enrollment_codes")
    op.drop_index("uq_agent_sessions_credential", table_name="agent_sessions")
    op.drop_constraint("ck_agent_sessions_revoked_closed", "agent_sessions", type_="check")
    op.drop_constraint("ck_agent_sessions_digest", "agent_sessions", type_="check")
    op.drop_column("agent_sessions", "revoked_reason")
    op.drop_column("agent_sessions", "expires_at")
    op.drop_column("agent_sessions", "credential_digest")
