"""Migration 0004a (phase 02d, D.8) on real PostgreSQL 16. After upgrade, the platform_events event-type CHECK allows
`inventory.updated`. Downgrade to 0004 re-adds the old list as NOT VALID, so new rows cannot use the new type while
the recorded history stays untouched. Upgrading again makes the constraint valid. Leaves the database at head."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

API_ROOT = Path(__file__).resolve().parents[2]
CONSTRAINT = "ck_platform_events_event_type"


def _alembic_config() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.set_main_option("path_separator", "os")
    return cfg


def _constraint(engine: Engine) -> tuple[str, bool]:
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT pg_get_constraintdef(c.oid), c.convalidated FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = 'platform_events' AND c.conname = :name"
            ),
            {"name": CONSTRAINT},
        ).one()
    return str(row[0]), bool(row[1])


def test_D8_migration_0004a_round_trip(owner_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])
    cfg = _alembic_config()

    command.upgrade(cfg, "head")
    definition, valid = _constraint(owner_engine)
    assert "inventory.updated" in definition
    assert valid

    command.downgrade(cfg, "0004")
    definition, valid = _constraint(owner_engine)
    assert "inventory.updated" not in definition
    assert "agent.lost" in definition
    assert not valid  # NOT VALID: enforced for new rows, existing history is not checked or changed

    command.upgrade(cfg, "head")
    definition, valid = _constraint(owner_engine)
    assert "inventory.updated" in definition
    assert valid
