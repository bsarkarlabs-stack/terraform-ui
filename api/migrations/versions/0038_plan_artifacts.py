"""Server-side raw plan artifacts of simulated saved plans (G04).

Revision ID: 0038_plan_artifacts
Revises: 0037_environment_types

Adds plan_artifacts: the raw plan document behind one plan_records row. Only the server reads it. The API and the UI
get the sanitized summary that sits on plan_records, never this row. The table is append-only (an update or a delete is
refused by the same trigger function the other lifecycle tables use), and the application role may only read and insert.

Downgrade drops the table. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0038_plan_artifacts"
down_revision: str | None = "0037_environment_types"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE plan_artifacts (
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          project_id uuid NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
          request_id uuid NOT NULL,
          plan_record_id uuid NOT NULL UNIQUE REFERENCES plan_records(id) ON DELETE RESTRICT,
          artifact jsonb NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT ck_plan_artifacts_size CHECK (pg_column_size(artifact) <= 65536)
        )
        """
    )
    op.execute(
        "CREATE TRIGGER trg_plan_artifacts_no_change BEFORE UPDATE OR DELETE ON plan_artifacts "
        "FOR EACH ROW EXECUTE FUNCTION sbe_reject_change()"
    )
    op.execute(
        "CREATE TRIGGER trg_plan_artifacts_no_truncate BEFORE TRUNCATE ON plan_artifacts "
        "FOR EACH STATEMENT EXECUTE FUNCTION sbe_reject_change()"
    )
    op.execute("GRANT SELECT, INSERT ON plan_artifacts TO sbe_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS plan_artifacts")
