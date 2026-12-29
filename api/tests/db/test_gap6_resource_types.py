"""GAP-6 on real PostgreSQL 16 (architecture review, 29 Dec 2026): key pairs and instance types are stored as inventory
items through the runtime role. Migration 0004g widens the resource type check; its downgrade restores the old check.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, insert
from sqlalchemy.exc import IntegrityError

from app.db.inventory import discovery_runs, inventory_items
from tests.db.helpers import new_target, uid
from tests.db.stage_b_support import make_project

API_ROOT = Path(__file__).resolve().parents[2]


def _alembic_config() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.set_main_option("path_separator", "os")
    return cfg


def _run_and_target(engine: Engine) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    project = make_project(engine)
    with engine.begin() as conn:
        target_id = new_target(conn, project["id"])
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target_id,
                account_ref="ref-gap6",
                region="us-east-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"gap6-{uid()}",
                requested_by="seed",
                item_count=0,
                started_at=datetime.now(UTC),
                finished_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
    return project["id"], target_id, uuid.UUID(str(run_id))


def _add_item(
    engine: Engine, project_id: uuid.UUID, target_id: uuid.UUID, run_id: uuid.UUID, resource_type: str, identifier: str
) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(inventory_items).values(
                project_id=project_id,
                target_id=target_id,
                account_ref="ref-gap6",
                region="us-east-1",
                resource_type=resource_type,
                identifier=identifier,
                source_status="ok",
                deployment_status="not_deployed",
                ownership_status="unmanaged",
                observed_run_id=run_id,
                observed_at=datetime.now(UTC),
            )
        )


def test_gap6_a_key_pair_is_stored_as_an_inventory_item_and_an_instance_type_is_not(app_engine: Engine) -> None:
    """Key pairs are inventory. Instance types are a reference catalog and are refused here (owner decision)."""
    project_id, target_id, run_id = _run_and_target(app_engine)

    _add_item(app_engine, project_id, target_id, run_id, "key_pair", f"key-{uuid.uuid4().hex[:17]}")
    with pytest.raises(IntegrityError):
        _add_item(app_engine, project_id, target_id, run_id, "instance_type", "t3.micro")

    with app_engine.connect() as conn:
        count = conn.exec_driver_sql(
            "SELECT count(*) FROM inventory_items WHERE target_id = %s AND resource_type = 'key_pair'",
            (target_id,),
        ).scalar_one()
    assert count == 1


def test_gap6_an_unknown_resource_type_is_still_refused(app_engine: Engine) -> None:
    project_id, target_id, run_id = _run_and_target(app_engine)

    with pytest.raises(IntegrityError) as excinfo:
        _add_item(app_engine, project_id, target_id, run_id, "launch_template", "lt-0000test")
    assert "ck_inventory_items_resource_type" in str(excinfo.value.orig)


def test_gap6_migration_0004g_reverses_and_restores_the_resource_type_check(
    owner_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])
    cfg = _alembic_config()
    project_id, target_id, run_id = _run_and_target(owner_engine)

    command.downgrade(cfg, "0004f")
    with pytest.raises(IntegrityError):
        _add_item(owner_engine, project_id, target_id, run_id, "key_pair", f"key-{uuid.uuid4().hex[:17]}")

    command.upgrade(cfg, "head")
    _add_item(owner_engine, project_id, target_id, run_id, "key_pair", f"key-{uuid.uuid4().hex[:17]}")
