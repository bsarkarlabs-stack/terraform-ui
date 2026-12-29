"""D.7 on real PostgreSQL 16: a modify request references an inventory item of its own project and target.

T-D7-01: an item from another project (or another target, or an unknown id) is refused with the same code and message,
and no reference row is written. T-D7-02: an unverified item (deployment or ownership not_verified or unknown) is
refused. T-D7-03: a valid managed, deployed item is stored with its item id and the discovery run that observed it, and
a second reference to the same request is refused. T-D7-04: an unmanaged item is refused, deployed or not. T-D7-05: a
managed, not-deployed item is allowed for a configuration-only change. T-D7-06: an item without an observed run is a
controlled refusal code (409 at the API), never an exception. Migration 0004b round trip at the end.

Requests are created through the existing create_request service, in the same transaction as the reference, which is
how the API will call it. No AWS call: inventory rows are written directly.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, insert, select, text

from app.auth.identity import Identity
from app.db.inventory import discovery_runs, inventory_items, request_inventory_refs
from app.db.schema import metadata
from app.services.inventory import (
    ModifyReference,
    ModifyReferenceError,
    modify_reference_for_request,
    record_modify_reference,
)
from app.services.requests_db import create_request, dashboard_actor
from tests.db.helpers import uid
from tests.db.stage_b_support import GOOD_CONFIG, make_project, make_target, make_user

API_ROOT = Path(__file__).resolve().parents[2]


def _modify_request(
    conn: Any,
    project: dict[str, Any],
    target: dict[str, Any],
    user: dict[str, Any],
    resource_type: str = "aws_subnet",
    operation: str = "modify",
) -> uuid.UUID:
    """A request created through the existing service. A modify request names its resource by a typed reference."""
    configuration = dict(GOOD_CONFIG)
    if operation == "modify":
        configuration["resource_reference"] = f"{resource_type}.web"
    request_id, _, _ = create_request(
        conn,
        project_id=project["id"],
        actor=dashboard_actor(Identity(user_id=user["id"], login=user["login"])),
        idempotency_key=f"d7-{uid()}-key",
        target_key=target["key"],
        operation=operation,
        resource_type=resource_type,
        summary="D.7 modify",
        configuration=configuration,
    )
    return uuid.UUID(str(request_id))


def _item(
    engine: Engine,
    project: dict[str, Any],
    target: dict[str, Any],
    resource_type: str = "subnet",
    *,
    deployment: str = "deployed",
    ownership: str = "managed",
) -> tuple[uuid.UUID, uuid.UUID]:
    """(item id, observed run id) for one inventory item of the target."""
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-d7",
                region="us-east-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"seed-{uid()}",
                requested_by="seed",
                item_count=1,
                finished_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
        item_id = conn.execute(
            insert(inventory_items)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-d7",
                region="us-east-1",
                resource_type=resource_type,
                identifier=f"{resource_type}-{uid()}",
                source_status="ok",
                deployment_status=deployment,
                ownership_status=ownership,
                observed_run_id=run_id,
            )
            .returning(inventory_items.c.id)
        ).scalar_one()
    return uuid.UUID(str(item_id)), uuid.UUID(str(run_id))


def _refs_for(engine: Engine, request_id: uuid.UUID) -> list[Any]:
    with engine.connect() as conn:
        return list(
            conn.execute(select(request_inventory_refs).where(request_inventory_refs.c.request_id == request_id)).all()
        )


def _refuse(engine: Engine, project: dict[str, Any], request_id: uuid.UUID, item_id: uuid.UUID) -> str:
    with pytest.raises(ModifyReferenceError) as refused:
        with engine.begin() as conn:
            record_modify_reference(conn, project["id"], request_id, item_id)
    return refused.value.code


@contextmanager
def _without_observed_run_column(owner_engine: Engine) -> Iterator[None]:
    """observed_run_id is NOT NULL, so a NULL item needs the constraint dropped for the test. It is put back after."""
    with owner_engine.begin() as conn:
        conn.execute(text("ALTER TABLE inventory_items ALTER COLUMN observed_run_id DROP NOT NULL"))
    try:
        yield
    finally:
        with owner_engine.begin() as conn:
            conn.execute(text("DELETE FROM inventory_items WHERE observed_run_id IS NULL"))
            conn.execute(text("ALTER TABLE inventory_items ALTER COLUMN observed_run_id SET NOT NULL"))


def _null_run_item(owner_engine: Engine, project: dict[str, Any], target: dict[str, Any], deployment: str) -> uuid.UUID:
    """A managed item with no observed run. Only usable inside _without_observed_run_column."""
    with owner_engine.begin() as conn:
        item_id = conn.execute(
            insert(inventory_items)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-d7",
                region="us-east-1",
                resource_type="subnet",
                identifier=f"subnet-{uid()}",
                source_status="ok",
                deployment_status=deployment,
                ownership_status="managed",
                observed_run_id=None,
            )
            .returning(inventory_items.c.id)
        ).scalar_one()
    return uuid.UUID(str(item_id))


# --- T-D7-01: an item of another project, another target or unknown is refused the same way ------------------------


def test_T_D7_01_an_item_from_another_project_is_refused_like_an_unknown_one(app_engine: Engine) -> None:
    project = make_project(app_engine)
    other = make_project(app_engine)
    target = make_target(app_engine, project)
    other_target = make_target(app_engine, other)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    foreign_item, _ = _item(app_engine, other, other_target)
    same_project_other_target, _ = _item(app_engine, project, make_target(app_engine, project))

    codes = {
        _refuse(app_engine, project, request_id, foreign_item),
        _refuse(app_engine, project, request_id, uuid.uuid4()),
        _refuse(app_engine, project, request_id, same_project_other_target),
    }
    assert codes == {"not_found"}
    assert _refs_for(app_engine, request_id) == []


def test_T_D7_01_a_foreign_request_id_is_not_found(app_engine: Engine) -> None:
    project = make_project(app_engine)
    other = make_project(app_engine)
    other_target = make_target(app_engine, other)
    user = make_user(app_engine, other, "requester")
    with app_engine.begin() as conn:
        foreign_request = _modify_request(conn, other, other_target, user)
    item, _ = _item(app_engine, project, make_target(app_engine, project))

    assert _refuse(app_engine, project, foreign_request, item) == "not_found"


# --- T-D7-02: unverified items are refused ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("deployment", "ownership", "code"),
    [
        ("not_verified", "managed", "not_verified"),
        ("unknown", "managed", "not_verified"),
        ("deployed", "unknown", "not_verified"),
        ("deployed", "not_verified", "not_verified"),
        ("pending", "managed", "not_verified"),
    ],
)
def test_T_D7_02_unverified_items_are_refused(app_engine: Engine, deployment: str, ownership: str, code: str) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    item, _ = _item(app_engine, project, target, deployment=deployment, ownership=ownership)

    assert _refuse(app_engine, project, request_id, item) == code
    assert _refs_for(app_engine, request_id) == []


def test_T_D7_02_a_reference_must_match_the_resource_type(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user, resource_type="aws_subnet")
    instance, _ = _item(app_engine, project, target, "instance")

    assert _refuse(app_engine, project, request_id, instance) == "type_mismatch"


def test_T_D7_02_only_a_modify_request_takes_a_reference(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user, operation="create")
    item, _ = _item(app_engine, project, target)

    assert _refuse(app_engine, project, request_id, item) == "not_modify"


# --- T-D7-03: a valid item is stored with its item id and the observed run id ----------------------------------------


def test_T_D7_03_a_valid_item_is_stored_with_the_observed_run_id(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    item, run_id = _item(app_engine, project, target, deployment="deployed", ownership="managed")

    with app_engine.begin() as conn:
        stored = record_modify_reference(conn, project["id"], request_id, item)
    assert stored == ModifyReference(
        request_id=request_id, target_id=uuid.UUID(str(target["id"])), item_id=item, observed_run_id=run_id
    )

    with app_engine.connect() as conn:
        row = modify_reference_for_request(conn, project["id"], request_id)
    assert row is not None
    assert (row.item_id, row.observed_run_id, row.target_id) == (item, run_id, target["id"])

    # One reference per request: a second one is refused and the first stays.
    assert _refuse(app_engine, project, request_id, item) == "already_referenced"
    assert [r.item_id for r in _refs_for(app_engine, request_id)] == [item]


# --- T-D7-04: an unmanaged item is refused in every case -------------------------------------------------------------


@pytest.mark.parametrize("deployment", ["deployed", "not_deployed", "not_verified"])
def test_T_D7_04_an_unmanaged_item_is_refused_whatever_its_deployment(app_engine: Engine, deployment: str) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    item, _ = _item(app_engine, project, target, deployment=deployment, ownership="unmanaged")

    assert _refuse(app_engine, project, request_id, item) == "not_managed"
    assert _refs_for(app_engine, request_id) == []


# --- T-D7-05: a managed, not-deployed item is allowed for a configuration-only change --------------------------------


def test_T_D7_05_a_managed_not_deployed_item_is_allowed_for_a_config_only_change(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    item, run_id = _item(app_engine, project, target, deployment="not_deployed", ownership="managed")

    with app_engine.begin() as conn:
        stored = record_modify_reference(conn, project["id"], request_id, item)
    assert (stored.item_id, stored.observed_run_id) == (item, run_id)
    assert [(r.item_id, r.observed_run_id) for r in _refs_for(app_engine, request_id)] == [(item, run_id)]


# --- T-D7-06: an item without an observed run is a controlled refusal, not an error ----------------------------------


@pytest.mark.parametrize("deployment", ["deployed", "not_deployed"])
def test_T_D7_06_an_item_without_an_observed_run_is_refused_with_a_code(
    app_engine: Engine, owner_engine: Engine, deployment: str
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    with _without_observed_run_column(owner_engine):
        item = _null_run_item(owner_engine, project, target, deployment)
        assert _refuse(app_engine, project, request_id, item) == "no_observed_run"
    assert _refs_for(app_engine, request_id) == []


def test_T_D7_03_the_reference_row_keeps_its_run_after_a_later_run(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    item, first_run = _item(app_engine, project, target)
    with app_engine.begin() as conn:
        record_modify_reference(conn, project["id"], request_id, item)

    # A later run observes the same item; the reference still names the run it was stored with.
    with app_engine.begin() as conn:
        later_run = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-d7",
                region="us-east-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"later-{uid()}",
                requested_by="seed",
                item_count=1,
                finished_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
        conn.execute(inventory_items.update().where(inventory_items.c.id == item).values(observed_run_id=later_run))
    assert first_run != later_run
    assert [r.observed_run_id for r in _refs_for(app_engine, request_id)] == [first_run]


# --- migration 0004b -----------------------------------------------------------------------------------------------


def test_D7_migration_0004b_round_trip(owner_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.set_main_option("path_separator", "os")

    def table_exists() -> bool:
        with owner_engine.connect() as conn:
            return bool(
                conn.execute(text("SELECT to_regclass('public.request_inventory_refs') IS NOT NULL")).scalar_one()
            )

    command.upgrade(cfg, "head")
    assert table_exists()
    command.downgrade(cfg, "0004a")
    assert not table_exists()
    command.upgrade(cfg, "head")
    assert table_exists()

    with owner_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), metadata)
    assert [entry for entry in diff if "request_inventory_refs" in repr(entry)] == []
