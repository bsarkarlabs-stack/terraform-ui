"""Environment type and customer-defined environment name (Task 1).

Revision ID: 0037_environment_types
Revises: 0036_project_workspace_mode

Adds targets.environment_name (the customer-defined name, for example "payments-staging-eu"). Existing targets get their
key as the name. The column stays nullable so older writers (and fixtures) that do not set it keep working; a NULL name
reads as the key. The environment columns (targets and aws_accounts) now accept the types dev,
qa, staging, uat, production and custom. The legacy value "other" stays allowed, so old rows remain valid and are read
as "custom". Nothing is rewritten: old values keep their meaning.

Downgrade maps dev, qa and custom back to "other", restores the four-value constraints and drops environment_name.
Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037_environment_types"
down_revision: str | None = "0036_project_workspace_mode"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_VALUES = ("dev", "qa", "staging", "uat", "production", "custom", "other")
OLD_VALUES = ("uat", "staging", "production", "other")


def _in_list(values: tuple[str, ...]) -> str:
    return "environment IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    op.add_column("targets", sa.Column("environment_name", sa.String(length=64), nullable=True))
    op.execute("UPDATE targets SET environment_name = key WHERE environment_name IS NULL")
    op.create_check_constraint(
        "ck_targets_environment_name_len",
        "targets",
        "environment_name IS NULL OR char_length(environment_name) BETWEEN 1 AND 64",
    )

    op.drop_constraint("ck_targets_environment", "targets", type_="check")
    op.create_check_constraint("ck_targets_environment", "targets", _in_list(NEW_VALUES))
    op.drop_constraint("ck_aws_accounts_environment", "aws_accounts", type_="check")
    op.create_check_constraint("ck_aws_accounts_environment", "aws_accounts", _in_list(NEW_VALUES))


def downgrade() -> None:
    op.execute("UPDATE targets SET environment = 'other' WHERE environment IN ('dev', 'qa', 'custom')")
    op.execute("UPDATE aws_accounts SET environment = 'other' WHERE environment IN ('dev', 'qa', 'custom')")

    op.drop_constraint("ck_aws_accounts_environment", "aws_accounts", type_="check")
    op.create_check_constraint("ck_aws_accounts_environment", "aws_accounts", _in_list(OLD_VALUES))
    op.drop_constraint("ck_targets_environment", "targets", type_="check")
    op.create_check_constraint("ck_targets_environment", "targets", _in_list(OLD_VALUES))

    op.drop_constraint("ck_targets_environment_name_len", "targets", type_="check")
    op.drop_column("targets", "environment_name")
