"""R2 (review fix): composite foreign keys to the target and the request, not only to the project.

Revision ID: 0008_db_composite_fks
Revises: 0007_grants_hardening

Before this revision a child row could point at a parent of the same project but another target or another request:
requests.stack_id, request_inventory_refs.item_id and request_inventory_refs.observed_run_id checked only project_id,
and job_attempts.job_id, leases.job_attempt_id and code_revisions.job_attempt_id checked only project_id.

This revision adds one UNIQUE constraint per parent on the pair the children must match, and one composite foreign key
per child that names that pair. The existing project foreign keys stay in place. A NULL in a nullable column skips the
new key (PostgreSQL MATCH SIMPLE), as it does for the project keys.

Runtime role: outside APP_ENV=test this revision requires the PostgreSQL role sbe_app to exist and raises a clear error
when it does not. Revisions 0002 to 0005 skip their grants silently in that case; this one does not change them.

Offline SQL generation cannot query pg_roles, so the role check runs only in an online migration.

Downgrade: drops the new foreign keys first, then the new unique constraints. It changes no data.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0008_db_composite_fks"
down_revision: str | None = "0007_grants_hardening"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "sbe_app"

# (constraint name, table, columns): the pair a child must match in its parent.
PARENT_UNIQUES: tuple[tuple[str, str, tuple[str, str]], ...] = (
    ("uq_requests_id_target", "requests", ("id", "target_id")),
    ("uq_stacks_id_target", "stacks", ("id", "target_id")),
    ("uq_discovery_runs_id_target", "discovery_runs", ("id", "target_id")),
    ("uq_inventory_items_id_target", "inventory_items", ("id", "target_id")),
    ("uq_jobs_id_request", "jobs", ("id", "request_id")),
    ("uq_job_attempts_id_request", "job_attempts", ("id", "request_id")),
)

# (constraint name, child table, child columns, parent table, parent columns).
CHILD_FKS: tuple[tuple[str, str, tuple[str, str], str, tuple[str, str]], ...] = (
    ("fk_requests_stack_target", "requests", ("stack_id", "target_id"), "stacks", ("id", "target_id")),
    (
        "fk_request_inventory_refs_request_target",
        "request_inventory_refs",
        ("request_id", "target_id"),
        "requests",
        ("id", "target_id"),
    ),
    (
        "fk_request_inventory_refs_item_target",
        "request_inventory_refs",
        ("item_id", "target_id"),
        "inventory_items",
        ("id", "target_id"),
    ),
    (
        "fk_request_inventory_refs_run_target",
        "request_inventory_refs",
        ("observed_run_id", "target_id"),
        "discovery_runs",
        ("id", "target_id"),
    ),
    (
        "fk_inventory_items_run_target",
        "inventory_items",
        ("observed_run_id", "target_id"),
        "discovery_runs",
        ("id", "target_id"),
    ),
    (
        "fk_terraform_roots_run_target",
        "terraform_roots",
        ("observed_run_id", "target_id"),
        "discovery_runs",
        ("id", "target_id"),
    ),
    ("fk_job_attempts_job_request", "job_attempts", ("job_id", "request_id"), "jobs", ("id", "request_id")),
    (
        "fk_leases_attempt_request",
        "leases",
        ("job_attempt_id", "request_id"),
        "job_attempts",
        ("id", "request_id"),
    ),
    (
        "fk_code_revisions_attempt_request",
        "code_revisions",
        ("job_attempt_id", "request_id"),
        "job_attempts",
        ("id", "request_id"),
    ),
)


def _require_app_role() -> None:
    """Outside test mode the runtime role must exist. A missing role stops the migration with a clear message."""
    if os.environ.get("APP_ENV", "") == "test":
        return
    if context.is_offline_mode():
        return  # offline SQL cannot read pg_roles; the online run performs the check
    found = op.get_bind().execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": APP_ROLE}).scalar()
    if found is None:
        raise RuntimeError(
            f"Migration 0008_db_composite_fks requires the PostgreSQL role '{APP_ROLE}', which does not exist in this "
            "database. Create it first (db/init/10-app-role.sh creates it in the Compose stack), then run the migration "
            "again. APP_ENV=test skips this check for a bare test database."
        )


def upgrade() -> None:
    _require_app_role()
    for name, table, columns in PARENT_UNIQUES:
        op.create_unique_constraint(name, table, list(columns))
    for name, child, child_columns, parent, parent_columns in CHILD_FKS:
        op.create_foreign_key(name, child, parent, list(child_columns), list(parent_columns))


def downgrade() -> None:
    for name, child, _child_columns, _parent, _parent_columns in reversed(CHILD_FKS):
        op.drop_constraint(name, child, type_="foreignkey")
    for name, table, _columns in reversed(PARENT_UNIQUES):
        op.drop_constraint(name, table, type_="unique")
