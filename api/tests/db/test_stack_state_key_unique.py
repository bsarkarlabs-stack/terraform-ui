"""GAP-4 (architecture review, 29 Dec 2026): a stack's state key reference is unique per project.

Real PostgreSQL 16. The migration 0004d must apply on a clean database, must be reversible without data changes, and
the database must reject a second stack with the same state key in the same project. A state key may repeat across
projects, and stacks without a state key are not constrained.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, insert, text
from sqlalchemy.exc import IntegrityError

from app.db.schema import stacks
from tests.db.helpers import new_project, new_target

API_ROOT = Path(__file__).resolve().parents[2]
CONSTRAINT = "uq_stacks_project_state_key"


def _alembic_config() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.set_main_option("path_separator", "os")
    return cfg


def _constraint_exists(engine: Engine) -> bool:
    with engine.connect() as conn:
        return bool(
            conn.execute(
                text("SELECT 1 FROM pg_constraint WHERE conname = :name AND contype = 'u'"),
                {"name": CONSTRAINT},
            ).scalar()
        )


def _add_stack(
    engine: Engine, project_id: uuid.UUID, target_id: uuid.UUID, source_dir: str, state_key: str | None
) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(stacks).values(
                project_id=project_id,
                target_id=target_id,
                source_dir=source_dir,
                state_key_ref=state_key,
                status="active",
            )
        )


def test_gap4_migration_adds_the_constraint_and_can_be_reversed(
    owner_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])
    cfg = _alembic_config()

    assert _constraint_exists(owner_engine), "a clean upgrade to head must create the constraint"
    command.downgrade(cfg, "0004c")
    assert not _constraint_exists(owner_engine)
    command.upgrade(cfg, "head")
    assert _constraint_exists(owner_engine)


def test_gap4_second_stack_with_the_same_state_key_in_one_project_is_rejected(app_engine: Engine) -> None:
    with app_engine.begin() as conn:
        project_id = new_project(conn)
        target_id = new_target(conn, project_id)
    _add_stack(app_engine, project_id, target_id, f"stacks/a-{uuid.uuid4().hex[:8]}", "state-shared")

    with pytest.raises(IntegrityError) as excinfo:
        _add_stack(app_engine, project_id, target_id, f"stacks/b-{uuid.uuid4().hex[:8]}", "state-shared")
    assert CONSTRAINT in str(excinfo.value.orig)


def test_gap4_the_same_state_key_is_allowed_in_another_project(app_engine: Engine) -> None:
    key = f"state-{uuid.uuid4().hex[:8]}"
    for _ in range(2):
        with app_engine.begin() as conn:
            project_id = new_project(conn)
            target_id = new_target(conn, project_id)
        _add_stack(app_engine, project_id, target_id, "stacks/net", key)


def test_gap4_stacks_without_a_state_key_are_not_constrained(app_engine: Engine) -> None:
    with app_engine.begin() as conn:
        project_id = new_project(conn)
        target_id = new_target(conn, project_id)
    _add_stack(app_engine, project_id, target_id, "stacks/one", None)
    _add_stack(app_engine, project_id, target_id, "stacks/two", None)
