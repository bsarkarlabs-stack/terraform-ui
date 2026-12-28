"""Migration 0004 (phase 02d, D.5) on real PostgreSQL 16: down to 0003 and back up to head. The discovery tables
and their status constraints come back, and the models match the migrated tables (no drift for the two new
tables). The test leaves the database at head for the tests that run after it."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, text

from app.db.inventory import discovery_runs, inventory_items  # noqa: F401  (registers the tables on metadata)
from app.db.schema import metadata

API_ROOT = Path(__file__).resolve().parents[2]
NEW_TABLES = {"discovery_runs", "inventory_items"}


def _alembic_config() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.set_main_option("path_separator", "os")
    return cfg


def _public_tables(engine: Engine) -> set[str]:
    with engine.connect() as conn:
        return set(
            conn.execute(
                text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
            ).scalars()
        )


def _constraint_names(engine: Engine) -> set[str]:
    with engine.connect() as conn:
        return set(conn.execute(text("SELECT conname FROM pg_constraint")).scalars())


def test_D5_migration_0004_round_trip_and_no_drift(owner_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])
    cfg = _alembic_config()

    command.upgrade(cfg, "head")
    assert NEW_TABLES <= _public_tables(owner_engine)

    command.downgrade(cfg, "0003")
    assert not (NEW_TABLES & _public_tables(owner_engine))
    assert "ck_inventory_items_ownership_status" not in _constraint_names(owner_engine)

    command.upgrade(cfg, "head")
    assert NEW_TABLES <= _public_tables(owner_engine)
    constraints = _constraint_names(owner_engine)
    assert {
        "ck_inventory_items_ownership_status",
        "ck_inventory_items_deployment_status",
        "ck_inventory_items_source_status",
        "ck_discovery_runs_finished",
        "uq_discovery_runs_project_key",
        "uq_inventory_items_target_identifier",
    } <= constraints

    # Models and migrated tables agree for the two new tables (the other tables are checked by T-B1-05).
    with owner_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), metadata)
    drift = [entry for entry in diff if any(name in repr(entry) for name in NEW_TABLES)]
    assert drift == []
