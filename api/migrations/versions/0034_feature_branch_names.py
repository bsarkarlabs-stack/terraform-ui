"""Feature branch names for request commits: feature/YYYY-MM-DD-req-id-task, next to the legacy req/ names.

Revision ID: 0034_feature_branch_names
Revises: 0033_enrollment_credential

The request branch is now decided at the first claim and stored in the workspace binding. Commits made before this
migration keep their req/ branch names, which stay valid. Downgrade restores the req/ rule and fails if a feature
branch row already exists. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0034_feature_branch_names"
down_revision: str | None = "0033_enrollment_credential"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_local_commits_branch", "local_commits", type_="check")
    op.create_check_constraint(
        "ck_local_commits_branch",
        "local_commits",
        "branch LIKE 'req/%' OR branch LIKE 'feature/%'",
    )


def downgrade() -> None:
    op.drop_constraint("ck_local_commits_branch", "local_commits", type_="check")
    op.create_check_constraint("ck_local_commits_branch", "local_commits", "branch LIKE 'req/%'")
