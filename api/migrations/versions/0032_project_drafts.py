"""Project onboarding drafts: the saved state of the Create Project wizard, one row per draft.

Revision ID: 0032_project_drafts
Revises: 0031_mcp_project_access

A draft belongs to the user who created it and is read and written only by that user. Its payload is the wizard's
answers as JSON; nothing in it is a credential. Creating the project is a separate step that validates the whole
payload, and only then writes the projects row. The draft keeps the slug it created.
Runtime role sbe_app gets SELECT, INSERT and UPDATE. No DELETE is granted here.
Downgrade drops the table. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0032_project_drafts"
down_revision: str | None = "0031_mcp_project_access"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "project_drafts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False, server_default=""),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("step", sa.SmallInteger(), nullable=False, server_default=sa.text("1")),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("project_slug", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("status IN ('draft', 'created')", name="ck_project_drafts_status"),
        sa.CheckConstraint("step BETWEEN 1 AND 9", name="ck_project_drafts_step"),
    )
    op.create_index("ix_project_drafts_owner", "project_drafts", ["owner_user_id", "updated_at"])
    op.execute("GRANT SELECT, INSERT, UPDATE ON project_drafts TO sbe_app")


def downgrade() -> None:
    op.drop_index("ix_project_drafts_owner", table_name="project_drafts")
    op.drop_table("project_drafts")
