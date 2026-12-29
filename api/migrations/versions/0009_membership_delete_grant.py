"""Membership removal grant for the runtime role sbe_app (Tech Lead decision, provisional; Stage F moves to 0010).

Revision ID: 0009_membership_delete_grant
Revises: 0008_db_composite_fks

No table or column changes. The member removal route (DELETE /api/v1/projects/{slug}/members/{login}) deletes one
row of project_memberships as sbe_app. The runtime role needs DELETE on that table for the route to work.

- Hard delete, not soft delete: the route removes the membership row itself. No deleted_at column is added.
- Only project_memberships gets DELETE. No other table receives a DELETE grant from this revision.

On the base revisions this privilege is already present: 0007_grants_hardening grants DELETE on project_memberships to
sbe_app (review must-fix M5). This revision repeats that grant so the privilege is recorded in its own revision, and
the grant is idempotent: granting a privilege the role already holds changes nothing.

The grant is skipped when the role does not exist (a bare test database), the same pattern as 0002 to 0007.

Downgrade: a no-op. The privilege belongs to 0007. Revoking it here would also remove the grant that 0007 gives, and the
database would no longer match the state at 0008. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0009_membership_delete_grant"
down_revision: str | None = "0008_db_composite_fks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT DELETE ON project_memberships TO sbe_app;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    # No-op by design: DELETE on project_memberships is granted by 0007_grants_hardening, not by this revision.
    pass
