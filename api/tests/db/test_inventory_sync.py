"""Background sync for discovery on real PostgreSQL 16 (phase 02d, D.8).

T-D8-01: one scheduled run per target per slot. Eight threads race for the same slot and exactly one run is created.
The next slot creates a new run, and SBE_DISCOVERY_MINUTES 0 disables the schedule.
T-D8-02: a finished run writes a project-scoped `inventory.updated` event that the SSE stream sends. The payload has no
AWS values, and another project never reads it.

No real AWS call: the collector is a stub, or the default collector is used where no read role is set (the run then
fails with a short code and never reaches AWS).
"""

from __future__ import annotations

import asyncio
import threading
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Engine, insert, select

from app.db.inventory import discovery_runs
from app.db.schema import aws_accounts, targets
from app.integrations.aws_discovery import AwsDiscoveryResult, CollectorOutcome, DiscoveredItem
from app.integrations.interfaces import NotConfiguredError
from app.routers.events_api import fetch_events, stream_events
from app.services.inventory import execute_run, slot_number, start_scheduled_runs
from app.services.inventory_scheduler import start_scheduler
from tests.db.helpers import admin_context, uid
from tests.db.stage_b_support import make_project
from tests.db.test_inventory_api import _connected_target

NOW = datetime(2030, 3, 1, 12, 7, tzinfo=UTC)


def _target_runs(engine: Engine, target_id: uuid.UUID) -> list[Any]:
    with engine.connect() as conn:
        return list(
            conn.execute(
                select(discovery_runs.c.id, discovery_runs.c.idempotency_key, discovery_runs.c.requested_by).where(
                    discovery_runs.c.target_id == target_id
                )
            ).all()
        )


def _unscheduled_target(engine: Engine, project: dict[str, Any]) -> uuid.UUID:
    """An active target whose account has no read role: it must never be scheduled."""
    key = f"noread-{uid()}"
    with engine.begin() as conn:
        account_id = conn.execute(
            insert(aws_accounts)
            .values(
                project_id=project["id"],
                label=f"acct-{uid()}",
                environment="uat",
                account_ref=f"ref-{uid()}",
                read_role_ref=None,
            )
            .returning(aws_accounts.c.id)
        ).scalar_one()
        target_id = conn.execute(
            insert(targets)
            .values(
                project_id=project["id"],
                key=key,
                label="UAT",
                environment="uat",
                region_label="us-east-1",
                aws_account_id=account_id,
            )
            .returning(targets.c.id)
        ).scalar_one()
    return uuid.UUID(str(target_id))


# --- T-D8-01: one scheduled run per target per slot -----------------------------------------------------------------


def test_T_D8_01_minutes_zero_disables_the_schedule(app_engine: Engine) -> None:
    assert start_scheduler(app_engine, 0) is None
    assert start_scheduled_runs(app_engine, NOW, 0) == []


def test_T_D8_01_racing_processes_start_one_run_per_target_and_slot(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    no_read_role = _unscheduled_target(app_engine, project)

    barrier = threading.Barrier(8)
    started: list[list[uuid.UUID]] = []
    lock = threading.Lock()

    def race() -> None:
        barrier.wait()
        runs = start_scheduled_runs(app_engine, NOW, 60)
        with lock:
            started.append(runs)

    threads = [threading.Thread(target=race) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    slot = slot_number(NOW, 60)
    rows = _target_runs(app_engine, target["id"])
    assert len(rows) == 1
    assert rows[0].idempotency_key == f"slot:{target['id']}:{slot}"
    assert rows[0].requested_by == "scheduler"
    # Exactly one of the eight calls created this target's run.
    assert sum(1 for batch in started for run_id in batch if run_id == rows[0].id) == 1
    # A target without a read role is never scheduled.
    assert _target_runs(app_engine, no_read_role) == []


def test_T_D8_01_the_next_slot_starts_a_new_run(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)

    start_scheduled_runs(app_engine, NOW, 60)
    start_scheduled_runs(app_engine, NOW + timedelta(minutes=1), 60)  # same slot: no new run
    assert len(_target_runs(app_engine, target["id"])) == 1

    start_scheduled_runs(app_engine, NOW + timedelta(minutes=60), 60)  # next slot
    assert len(_target_runs(app_engine, target["id"])) == 2


# --- T-D8-02: a finished run writes inventory.updated, project-scoped and without AWS values -------------------------


def _stub_success(subnet_id: str) -> Any:
    def collect(read_role_ref: str | None, region: str) -> AwsDiscoveryResult:
        item = DiscoveredItem("subnet", subnet_id, "sbe-private-a", "unverified", {"cidr_block": "10.20.1.0/24"})
        return AwsDiscoveryResult(
            status="succeeded",
            error_code=None,
            items=(item,),
            outcomes=(CollectorOutcome("subnet", True, 1, 0, None),),
        )

    return collect


def _not_configured(read_role_ref: str | None, region: str) -> AwsDiscoveryResult:
    raise NotConfiguredError("AWS read role is not set on the account")


def _inventory_events(engine: Engine, project_id: uuid.UUID) -> list[dict[str, Any]]:
    return [event for event in fetch_events(engine, project_id, 0) if event["type"] == "inventory.updated"]


def test_T_D8_02_a_finished_run_writes_one_event_for_its_project_only(app_engine: Engine) -> None:
    project = make_project(app_engine)
    other = make_project(app_engine)
    target = _connected_target(app_engine, project)
    subnet_id = f"subnet-{uid()}"

    # The target is new, so this slot is new for it: the scheduler starts exactly one run for it.
    start_scheduled_runs(app_engine, NOW, 60)
    (own,) = _target_runs(app_engine, target["id"])
    run_id = uuid.UUID(str(own.id))

    execute_run(app_engine, run_id, collect=_stub_success(subnet_id))

    events = _inventory_events(app_engine, project["id"])
    mine = [event for event in events if event["payload"].get("run_id") == str(run_id)]
    assert len(mine) == 1
    payload = mine[0]["payload"]
    assert payload["target"] == target["key"]
    assert payload["status"] == "succeeded"
    assert payload["item_count"] == 1
    assert set(payload) <= {"target", "run_id", "status", "item_count", "error_code"}
    assert "ref-" not in str(payload) and subnet_id not in str(payload)
    assert mine[0]["actor_type"] == "system"

    assert [e for e in _inventory_events(app_engine, other["id"]) if e["payload"].get("run_id") == str(run_id)] == []


def test_T_D8_02_a_failed_run_also_writes_the_event_with_a_code_only(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    with app_engine.begin() as conn:
        run_id = uuid.UUID(
            str(
                conn.execute(
                    insert(discovery_runs)
                    .values(
                        project_id=project["id"],
                        target_id=target["id"],
                        account_ref="ref-sync",
                        region="us-east-1",
                        kind="aws",
                        status="running",
                        idempotency_key=f"sync-{uid()}",
                        requested_by="seed",
                    )
                    .returning(discovery_runs.c.id)
                ).scalar_one()
            )
        )

    execute_run(app_engine, run_id, collect=_not_configured)

    mine = [e for e in _inventory_events(app_engine, project["id"]) if e["payload"].get("run_id") == str(run_id)]
    assert len(mine) == 1
    assert mine[0]["payload"]["status"] == "failed"
    assert mine[0]["payload"]["error_code"] == "NotConfigured"


def test_T_D8_02_the_sse_stream_sends_the_inventory_updated_frame(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    with app_engine.begin() as conn:
        run_id = uuid.UUID(
            str(
                conn.execute(
                    insert(discovery_runs)
                    .values(
                        project_id=project["id"],
                        target_id=target["id"],
                        account_ref="ref-sync",
                        region="us-east-1",
                        kind="aws",
                        status="running",
                        idempotency_key=f"sync-{uid()}",
                        requested_by="seed",
                    )
                    .returning(discovery_runs.c.id)
                ).scalar_one()
            )
        )
    execute_run(app_engine, run_id, collect=_not_configured)

    async def frames() -> list[str]:
        return [
            frame
            async for frame in stream_events(
                app_engine,
                admin_context(app_engine, project["id"]),
                0,
                poll_seconds=0.0,
                keepalive_seconds=60.0,
                max_polls=1,
            )
        ]

    text = "".join(asyncio.run(frames()))
    assert "event: inventory.updated" in text
    assert str(run_id) in text
