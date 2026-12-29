"""Grants hardening for the runtime role sbe_app (review must-fix M5 and M6).

Revision ID: 0007_grants_hardening
Revises: 0006_stage_e_cursor

No table or column changes. Only the runtime role's privileges change:

- M5: project_memberships gets DELETE. The member removal route (DELETE /api/v1/projects/{slug}/members/{login}) deletes
  a membership row as sbe_app. Without this grant that route fails with a permission error. Only that route deletes
  memberships; no other DELETE is granted.
- M6: sbe_app had table-wide UPDATE on users, so it could set platform_admin on any user. The table-wide UPDATE is
  revoked and UPDATE is granted on display_name and status only (column level). The application code never updates
  platform_admin: the only update of it is the local seed (app/seed.py), which runs as the owner role.
  The application updates no column of users, so the narrower grant does not break a runtime path.
- M6 (INSERT): the runtime role has no INSERT on users. Nothing in api/app inserts a user at runtime; the only insert is
  the local seed (app/seed.py), which runs as the owner role. Without this, sbe_app could insert a user with
  platform_admin = true. Test fixtures that insert users through the runtime engine must use the owner engine.

The grants are skipped when the role does not exist (a bare test database), the same pattern as 0002 to 0006.

Downgrade: restores table-wide UPDATE on users and removes DELETE on project_memberships from the role.
Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0007_grants_hardening"
down_revision: str | None = "0006_stage_e_cursor"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT DELETE ON project_memberships TO sbe_app;
            REVOKE UPDATE ON users FROM sbe_app;
            GRANT UPDATE (display_name, status) ON users TO sbe_app;
            REVOKE INSERT ON users FROM sbe_app;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT INSERT ON users TO sbe_app;
            REVOKE UPDATE (display_name, status) ON users FROM sbe_app;
            GRANT UPDATE ON users TO sbe_app;
            REVOKE DELETE ON project_memberships FROM sbe_app;
          END IF;
        END
        $$;
        """
    )
