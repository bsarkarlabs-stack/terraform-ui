"""Stage D inventory fixes on real PostgreSQL (phase 02d): B7, B12 (run audit), R6 (interrupted-run sweep).

B7: an AWS-only item that a later succeeded scan of its type does not see is no longer deployed (not_deployed). It keeps
the observed_run_id of the last run that saw it. A partial scan of the type changes nothing.
B12: the run finish is audited in the same transaction as the run update (`discovery.run.finish`).
R6: a run still `running` past the threshold becomes failed with error_code `Interrupted`, and is audited. A fresh
run is untouched. Only a `running` row is swept.

No real AWS call: the collectors and the catalog are stubs. Unit-level rules are in
tests/unit/test_inventory_stage_d_fixes.py.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Engine, insert, select

from app.db.inventory import discovery_runs, inventory_items
from app.db.schema import audit_events
from app.integrations.aws_discovery import AwsDiscoveryResult, CatalogResult, CollectorOutcome, DiscoveredItem
from app.services.inventory import execute_run, sweep_stale_runs
from tests.db.helpers import uid
from tests.db.stage_b_support import make_project
from tests.db.test_inventory_api import _connected_target

NOW = datetime(2030, 3, 1, 12, 7, tzinfo=UTC)
VPC_ID = "vpc-0123456789abcdef0"


def _new_run(
    engine: Engine, project: dict[str, Any], target: dict[str, Any], started_at: datetime | None = None
) -> uuid.UUID:
    values: dict[str, Any] = {
        "project_id": project["id"],
        "target_id": target["id"],
        "account_ref": f"ref-{uid()}",
        "region": "us-east-1",
        "kind": "aws",
        "status": "running",
        "idempotency_key": f"stage-d-{uid()}",
        "requested_by": "stage-d-test",
    }
    if started_at is not None:
        values["started_at"] = started_at
    with engine.begin() as conn:
        run_id = conn.execute(insert(discovery_runs).values(**values).returning(discovery_runs.c.id)).scalar_one()
    return uuid.UUID(str(run_id))


def _subnets(identifiers: list[str], *, status: str = "succeeded") -> AwsDiscoveryResult:
    items = tuple(
        DiscoveredItem("subnet", identifier, None, "unverified", {"cidr_block": "10.20.1.0/24"})
        for identifier in identifiers
    )
    return AwsDiscoveryResult(
        status=status,
        error_code=None if status == "succeeded" else "AccessDenied",
        items=items,
        outcomes=(CollectorOutcome("subnet", status == "succeeded", 1, 0, None),),
    )


def _no_catalog(read_role_ref: str | None, region: str) -> CatalogResult:
    return CatalogResult("failed", "NotConfigured", ())


def _item(engine: Engine, target: dict[str, Any], identifier: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            select(inventory_items.c.deployment_status, inventory_items.c.observed_run_id).where(
                inventory_items.c.target_id == target["id"], inventory_items.c.identifier == identifier
            )
        ).one()


def _audit(engine: Engine, project: dict[str, Any], action: str) -> list[Any]:
    with engine.connect() as conn:
        return list(
            conn.execute(
                select(audit_events.c.outcome, audit_events.c.target_id, audit_events.c.detail).where(
                    audit_events.c.project_id == project["id"], audit_events.c.action == action
                )
            ).all()
        )


# --- B7 ------------------------------------------------------------------------------------------------------------


def test_B7_an_aws_only_item_that_disappears_is_no_longer_deployed(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    first_run = _new_run(app_engine, project, target)
    execute_run(
        app_engine,
        first_run,
        collect=lambda read_role, region: _subnets(["subnet-0123456789abc0a", "subnet-0123456789abc0b"]),
        source=lambda: None,
        catalog_collect=_no_catalog,
    )
    assert _item(app_engine, target, "subnet-0123456789abc0b").deployment_status == "deployed"

    second_run = _new_run(app_engine, project, target)
    execute_run(
        app_engine,
        second_run,
        collect=lambda read_role, region: _subnets(["subnet-0123456789abc0a"]),
        source=lambda: None,
        catalog_collect=_no_catalog,
    )

    gone = _item(app_engine, target, "subnet-0123456789abc0b")
    assert gone.deployment_status == "not_deployed"
    assert gone.observed_run_id == first_run  # the last run that saw it stays visible
    assert _item(app_engine, target, "subnet-0123456789abc0a").deployment_status == "deployed"


def test_B7_a_partial_scan_of_the_type_changes_no_row(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    first_run = _new_run(app_engine, project, target)
    execute_run(
        app_engine,
        first_run,
        collect=lambda read_role, region: _subnets(["subnet-0123456789abc0c"]),
        source=lambda: None,
        catalog_collect=_no_catalog,
    )

    second_run = _new_run(app_engine, project, target)
    execute_run(
        app_engine,
        second_run,
        collect=lambda read_role, region: _subnets([], status="failed"),
        source=lambda: None,
        catalog_collect=_no_catalog,
    )

    assert _item(app_engine, target, "subnet-0123456789abc0c").deployment_status == "deployed"


# --- B12 -----------------------------------------------------------------------------------------------------------


def test_B12_the_run_finish_is_audited_in_the_same_transaction(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    run_id = _new_run(app_engine, project, target)

    execute_run(
        app_engine,
        run_id,
        collect=lambda read_role, region: _subnets(["subnet-0123456789abc0d"]),
        source=lambda: None,
        catalog_collect=_no_catalog,
    )

    rows = _audit(app_engine, project, "discovery.run.finish")
    assert len(rows) == 1
    assert rows[0].outcome == "allowed"
    assert rows[0].target_id == target["key"]
    assert rows[0].detail["state"] == "succeeded"
    assert rows[0].detail["count"] == 1


def test_B12_a_failed_run_is_audited_as_an_error_without_a_message(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    run_id = _new_run(app_engine, project, target)

    def failing(read_role: str | None, region: str) -> AwsDiscoveryResult:
        raise RuntimeError("a message that must never be stored")

    execute_run(app_engine, run_id, collect=failing, source=lambda: None, catalog_collect=_no_catalog)

    rows = _audit(app_engine, project, "discovery.run.finish")
    assert len(rows) == 1
    assert rows[0].outcome == "error"
    assert rows[0].detail == {"state": "failed", "count": 0, "code": "InternalError"}


# --- R6 ------------------------------------------------------------------------------------------------------------


def _run_status(engine: Engine, run_id: uuid.UUID) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            select(discovery_runs.c.status, discovery_runs.c.error_code, discovery_runs.c.finished_at).where(
                discovery_runs.c.id == run_id
            )
        ).one()


def test_R6_a_run_left_running_past_the_threshold_is_failed_as_interrupted(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    stale = _new_run(app_engine, project, target, started_at=NOW - timedelta(hours=3))
    fresh = _new_run(app_engine, project, target, started_at=NOW - timedelta(minutes=5))

    swept = sweep_stale_runs(app_engine, NOW, 60)

    assert stale in swept
    assert fresh not in swept
    stale_row = _run_status(app_engine, stale)
    assert stale_row.status == "failed"
    assert stale_row.error_code == "Interrupted"
    assert stale_row.finished_at is not None
    assert _run_status(app_engine, fresh).status == "running"
    rows = _audit(app_engine, project, "discovery.run.interrupted")
    assert [row.target_id for row in rows] == [target["key"]]


def test_R6_a_finished_run_is_never_swept(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    run_id = _new_run(app_engine, project, target, started_at=NOW - timedelta(hours=3))
    execute_run(
        app_engine,
        run_id,
        collect=lambda read_role, region: _subnets(["subnet-0123456789abc0e"]),
        source=lambda: None,
        catalog_collect=_no_catalog,
    )
    before = _run_status(app_engine, run_id)
    assert before.status == "succeeded"

    swept = sweep_stale_runs(app_engine, NOW, 60)

    assert run_id not in swept
    assert _run_status(app_engine, run_id) == before
