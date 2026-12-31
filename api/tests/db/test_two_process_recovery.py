"""I02-B / T-SI-03: an expired lease is recovered once when two real processes run the recovery pass together.

The parent claims the request with a live lease. Two worker processes then run the recovery sweep at the same instant,
after the lease has run out. Recovery writes the Pending state with a compare-and-set on state_version under the row
lock: the first writer closes the lease, writes one lease.expire audit row and one lease.expired event, and removes the
clone. The second writer's write is stale (StoreConflict), so it writes nothing and removes nothing.
"""

from __future__ import annotations

import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import Engine, func, select

from app.db.schema import audit_events, leases, platform_events, requests
from app.services.request_queue import RequestQueue
from tests.db.stage_b_support import TTL, Clock, make_project, make_source_repo, make_target, queue_for
from tests.db.two_process_worker import collect, seed_request, spawn

WORKERS = 2


def _count_events(engine: Engine, request_id: object, event_type: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                select(func.count())
                .select_from(platform_events)
                .where(platform_events.c.request_id == request_id, platform_events.c.event_type == event_type)
            ).scalar_one()
        )


def test_expired_lease_is_recovered_once_by_two_processes(app_engine: Engine, tmp_path: Path) -> None:
    source = make_source_repo(tmp_path)
    work = tmp_path / "work"
    project = make_project(app_engine)
    target = make_target(app_engine, project)

    claimed_at = Clock()
    expired_at = claimed_at.now + TTL + timedelta(minutes=1)

    # sweep_all() recovers every expired lease in the database (RequestQueue._sweep_all_locked lists all requests),
    # and the schema is shared by the whole test session (conftest.owner_engine resets it once). Leases that earlier
    # tests left open are already expired at expired_at, so they are closed here, in this process, before this test's
    # request exists. The two workers then see only this test's request, so their sum counts this request alone.
    drain_clock = Clock()
    drain_clock.now = expired_at
    drain = queue_for(app_engine, work, source, frozenset({project["slug"]}), drain_clock)
    drain.sweep_all()
    assert drain.sweep_all()["recovered"] == 0  # precondition: no other expired lease is left in the database

    code = seed_request(app_engine, project, target)
    queue: RequestQueue = queue_for(app_engine, work, source, frozenset({project["slug"]}), claimed_at)
    queue.claim(code, "agent-0")  # the parent holds the live lease and the clone
    assert (work / code).is_dir()

    start = time.time() + 12
    procs = [
        spawn(
            "sweep",
            {
                "slug": project["slug"],
                "now": expired_at.isoformat(),
                "work": str(work),
                "source": str(source),
                "start": start,
            },
        )
        for _ in range(WORKERS)
    ]
    results = [collect(proc) for proc in procs]

    # Exactly one process made the recovery; the other lost the compare-and-set and counted nothing.
    assert sum(result["recovered"] for result in results) == 1

    with app_engine.connect() as conn:
        request = conn.execute(select(requests.c.id, requests.c.state).where(requests.c.code == code)).one()
        open_leases = conn.execute(
            select(func.count())
            .select_from(leases)
            .where(leases.c.request_id == request.id, leases.c.released_at.is_(None))
        ).scalar_one()
        expire_audits = conn.execute(
            select(func.count())
            .select_from(audit_events)
            .where(audit_events.c.target_id == code, audit_events.c.action == "lease.expire")
        ).scalar_one()
    assert request.state == "Pending"
    assert open_leases == 0
    assert expire_audits == 1  # one audit row for the one recovery
    assert _count_events(app_engine, request.id, "lease.expired") == 1  # no duplicate platform event
    assert _count_events(app_engine, request.id, "request.retry_queued") == 1
    assert not (work / code).exists()  # the winning recovery removed the clone; the loser removed nothing
