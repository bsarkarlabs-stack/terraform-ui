"""Stage E (E.0): the SQLAlchemy models match the migrated PostgreSQL schema after `alembic upgrade head`.

Covers migrations 0004d to 0006. Real PostgreSQL 16 only. The owner_engine fixture runs the migrations; without
TEST_OWNER_DATABASE_URL the module is skipped with a clear reason (never silently passed). Alembic does not compare
CHECK constraints, so the named checks are compared separately.
"""

from __future__ import annotations

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import CheckConstraint, Engine, text

import app.db.inventory  # noqa: F401  registers the discovery and catalog tables on the shared metadata
from app.db.schema import metadata


def test_models_match_the_migrated_schema(owner_engine: Engine) -> None:
    with owner_engine.connect() as conn:
        diffs = compare_metadata(MigrationContext.configure(conn), metadata)
    assert diffs == [], diffs


def test_model_check_constraints_match_the_migrated_schema(owner_engine: Engine) -> None:
    expected = {
        (table.name, constraint.name)
        for table in metadata.sorted_tables
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint) and isinstance(constraint.name, str)
    }
    with owner_engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT conrelid::regclass::text, conname FROM pg_constraint "
                "WHERE contype = 'c' AND connamespace = 'public'::regnamespace"
            )
        ).all()
    actual = {(str(table), str(name)) for table, name in rows}
    only_in_database = sorted(actual - expected)
    only_in_models = sorted(expected - actual)
    assert actual == expected, f"only in database: {only_in_database}; only in models: {only_in_models}"
