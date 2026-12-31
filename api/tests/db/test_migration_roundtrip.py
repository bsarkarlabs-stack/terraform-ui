"""T-B1-05: the Stage B migration goes down to base and back up to head on real PostgreSQL 16, and the
result matches the SQLAlchemy metadata. The test leaves the database at head for the other tests.

The round trip drops the schema. These tests run only against the disposable test database named by
TEST_OWNER_DATABASE_URL (the compose test profile), never a real database. The managed helper is called with
allow_destructive=True only here."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from app.db.schema import metadata

API_ROOT = Path(__file__).resolve().parents[2]


def _alembic_config() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.set_main_option("path_separator", "os")
    return cfg


def _public_tables(engine: Engine) -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        ).scalars()
        return set(rows)


def test_t_b1_05_migration_round_trip(owner_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])
    cfg = _alembic_config()

    command.downgrade(cfg, "base")
    assert _public_tables(owner_engine) <= {"alembic_version"}

    command.upgrade(cfg, "head")
    expected = {table.name for table in metadata.sorted_tables}
    assert expected <= _public_tables(owner_engine)
    # The append-only trigger function comes back with the migration.
    with owner_engine.connect() as conn:
        assert conn.execute(text("SELECT to_regproc('sbe_reject_change') IS NOT NULL")).scalar_one()


def test_managed_round_trip_helper_runs_on_the_disposable_database(
    owner_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.ops.managed_db import ROUND_TRIP_STEPS, migration_round_trip

    monkeypatch.delenv("DATABASE_URL_MIGRATE", raising=False)
    report = migration_round_trip(
        role="sbe_owner",
        url=os.environ["TEST_OWNER_DATABASE_URL"],  # disposable test database only
        allow_destructive=True,
    )
    assert report.status == "PASS", report.reason
    assert report.steps == list(ROUND_TRIP_STEPS)
    expected = {table.name for table in metadata.sorted_tables}
    assert expected <= _public_tables(owner_engine)
