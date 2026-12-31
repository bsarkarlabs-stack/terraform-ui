"""I02-B / T-SI-04: one scheduled discovery run per target and slot, started by two real processes.

Two worker processes call start_scheduled_runs for the same instant (the same slot) at the same moment. Each run's
idempotency key is `slot:<target id>:<slot>`, and discovery_runs has a unique (project, key) constraint. The insert uses
ON CONFLICT DO NOTHING, so exactly one process gets the row back and only that process records the run.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, func, select

from app.db.inventory import discovery_runs
from app.db.schema import audit_events
from app.services.inventory import slot_number
from tests.db.stage_b_support import make_project
from tests.db.test_inventory_api import _connected_target
from tests.db.two_process_worker import collect, spawn

MINUTES = 60
WORKERS = 2


def test_scheduled_discovery_slot_creates_exactly_one_run_per_target_with_two_processes(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    now = datetime.now(UTC)
    start = time.time() + 12

    procs = [spawn("schedule", {"now": now.isoformat(), "minutes": MINUTES, "start": start}) for _ in range(WORKERS)]
    results: list[dict[str, Any]] = [collect(proc) for proc in procs]
    created = [run for result in results for run in result["runs"]]

    # No run was reported by both processes, so the slot never produced two runs anywhere in the database.
    assert len(created) == len(set(created))

    slot = slot_number(now, MINUTES)
    with app_engine.connect() as conn:
        rows = conn.execute(
            select(discovery_runs.c.id, discovery_runs.c.idempotency_key).where(
                discovery_runs.c.target_id == target["id"]
            )
        ).all()
        scheduled_audits = conn.execute(
            select(func.count())
            .select_from(audit_events)
            .where(audit_events.c.action == "discovery.run.scheduled", audit_events.c.target_id == target["key"])
        ).scalar_one()

    assert len(rows) == 1
    assert rows[0].idempotency_key == f"slot:{target['id']}:{slot}"
    assert sum(1 for run in created if run == str(rows[0].id)) == 1  # exactly one process owns this target's run
    assert scheduled_audits == 1  # the one run is audited once, in the same transaction as the insert
