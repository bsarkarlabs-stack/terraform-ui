"""I02-B / T-SI-01: two real processes race for one request (PostgreSQL 16, runtime role).

Two worker processes each attempt five claims on the same Pending request, released at the same instant. The claim is a
compare-and-set on state_version under the request row lock, so exactly one claim commits a lease. Every other attempt
is refused with LeaseError and writes nothing.

Skips only when the owner_engine fixture skips (TEST_OWNER_DATABASE_URL or TEST_APP_DATABASE_URL is unset).
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, select

from app.db.schema import audit_events, leases, requests
from app.domain.leases import LeaseError, acquire
from app.domain.request_state import RequestState
from app.store.postgres_requests import PostgresRequestStore
from tests.db.stage_b_support import TTL, Clock, make_project, make_source_repo, make_target, queue_for
from tests.db.two_process_worker import collect, seed_request, spawn

ATTEMPTS = 5
WORKERS = 2


def _request_row(engine: Engine, code: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            select(requests.c.id, requests.c.state, requests.c.state_version).where(requests.c.code == code)
        ).one()


def test_two_processes_claiming_one_request_produce_one_winner_and_one_lease(
    app_engine: Engine, tmp_path: Path
) -> None:
    source = make_source_repo(tmp_path)
    work = tmp_path / "work"
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    now = datetime.now(UTC)
    start = time.time() + 12  # both processes import the app first, then contend at the same instant

    procs = [
        spawn(
            "claim",
            {
                "code": code,
                "holder": f"agent-{index}",
                "slug": project["slug"],
                "now": now.isoformat(),
                "work": str(work),
                "source": str(source),
                "attempts": ATTEMPTS,
                "start": start,
            },
        )
        for index in range(WORKERS)
    ]
    results = [collect(proc) for proc in procs]

    # One winner across both processes, every other attempt refused, and no unexpected error type.
    assert sum(result["wins"] for result in results) == 1
    assert sum(result["refusals"] for result in results) == WORKERS * ATTEMPTS - 1
    assert all(result["other_errors"] == [] for result in results)

    row = _request_row(app_engine, code)
    assert row.state == "Claimed"
    with app_engine.connect() as conn:
        open_leases = conn.execute(
            select(func.count())
            .select_from(leases)
            .where(leases.c.request_id == row.id, leases.c.released_at.is_(None))
        ).scalar_one()
        epochs = conn.execute(select(leases.c.fencing_epoch).where(leases.c.request_id == row.id)).scalars().all()
        claims = conn.execute(
            select(func.count())
            .select_from(audit_events)
            .where(
                audit_events.c.target_type == "request",
                audit_events.c.target_id == code,
                audit_events.c.action == "request.claim",
            )
        ).scalar_one()
    assert open_leases == 1  # the partial unique index allows at most one; the winner's lease is the only one
    assert epochs == [1]  # no stale write opened a second lease or bumped the epoch
    assert claims == 1  # one request.claim audit row, written in the winner's transaction
    assert (work / code).is_dir()  # only the winner created the clone


def test_a_second_lease_written_next_to_an_open_one_is_refused_and_changes_nothing(
    app_engine: Engine, tmp_path: Path
) -> None:
    """Regression for the put() guard: a record whose version matches but that carries another token is refused."""
    source = make_source_repo(tmp_path)
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    clock = Clock()
    store = PostgresRequestStore(app_engine, clock=clock)
    queue_for(app_engine, tmp_path / "work", source, frozenset({project["slug"]}), clock).claim(code, "agent-0")

    current = store.get(code)
    assert current is not None and current.lease is not None
    rival, _ = acquire(current.id, RequestState.PENDING, None, "agent-2", clock.now, TTL)
    # The record was read after the claim, so its version matches: only the open-lease guard can refuse this write.
    with pytest.raises(LeaseError):
        store.put(current.with_changes(lease=rival))

    after = store.get(code)
    assert after is not None
    assert after.version == current.version  # nothing changed
    assert after.lease is not None and after.lease.token_digest == current.lease.token_digest
    with app_engine.connect() as conn:
        request_id = _request_row(app_engine, code).id
        open_leases = conn.execute(
            select(func.count())
            .select_from(leases)
            .where(leases.c.request_id == request_id, leases.c.released_at.is_(None))
        ).scalar_one()
    assert open_leases == 1
