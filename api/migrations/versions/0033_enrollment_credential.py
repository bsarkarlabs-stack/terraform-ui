"""Enrollment session credential: the platform creates it with each code and stores only its digest.

Revision ID: 0033_enrollment_credential
Revises: 0032_project_drafts

Adds agent_enrollments.credential_digest (nullable, SHA-256 hex). Codes created before this migration keep no digest and
register as before. Downgrade drops the column. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033_enrollment_credential"
down_revision: str | None = "0032_project_drafts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("agent_enrollments", sa.Column("credential_digest", sa.String(length=64), nullable=True))
    op.create_check_constraint(
        "ck_agent_enrollments_credential_len",
        "agent_enrollments",
        "credential_digest IS NULL OR char_length(credential_digest) = 64",
    )


def downgrade() -> None:
    op.drop_constraint("ck_agent_enrollments_credential_len", "agent_enrollments", type_="check")
    op.drop_column("agent_enrollments", "credential_digest")
