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
from sqlalchemy import Engine, func, select, update
from sqlalchemy.exc import DBAPIError

from app.db.schema import agent_sessions, agents, audit_events, job_attempts, jobs, leases, platform_events, requests
from app.domain.leases import LeaseError, acquire
from app.domain.request_state import RequestState
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import sqlstate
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


PRIVILEGE = "42501"


def _job_rows(engine: Engine, request_id: Any) -> list[Any]:
    with engine.connect() as conn:
        return conn.execute(select(jobs.c.id, jobs.c.status).where(jobs.c.request_id == request_id)).all()


def _attempt_rows(engine: Engine, request_id: Any) -> list[Any]:
    with engine.connect() as conn:
        return conn.execute(
            select(
                job_attempts.c.job_id,
                job_attempts.c.attempt_no,
                job_attempts.c.lease_epoch,
                job_attempts.c.status,
                job_attempts.c.ended_at,
            )
            .where(job_attempts.c.request_id == request_id)
            .order_by(job_attempts.c.attempt_no)
        ).all()


def _lease_rows(engine: Engine, request_id: Any) -> list[tuple[int, bool]]:
    """(fencing_epoch, is_open) for every lease on the request, in epoch order. Read only."""
    with engine.connect() as conn:
        rows = conn.execute(
            select(leases.c.fencing_epoch, leases.c.released_at)
            .where(leases.c.request_id == request_id)
            .order_by(leases.c.fencing_epoch)
        ).all()
    return [(row.fencing_epoch, row.released_at is None) for row in rows]


def _race_on_new_request(app_engine: Engine, tmp_path: Path) -> tuple[str, Any, list[dict[str, Any]]]:
    """The same two-process race as the first test. Returns the code, the row read before the race and the results."""
    source = make_source_repo(tmp_path)
    work = tmp_path / "work"
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    before = _request_row(app_engine, code)
    now = datetime.now(UTC)
    start = time.time() + 12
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
    return code, before, [collect(proc) for proc in procs]


def test_the_race_winner_has_one_open_job_one_active_attempt_and_one_version_step(
    app_engine: Engine, tmp_path: Path
) -> None:
    code, before, results = _race_on_new_request(app_engine, tmp_path)

    assert sum(result["wins"] for result in results) == 1
    assert sum(result["refusals"] for result in results) == WORKERS * ATTEMPTS - 1
    assert all(result["other_errors"] == [] for result in results)

    row = _request_row(app_engine, code)
    # One job row for the request, open and "running" as _open_claim sets it.
    job_rows = _job_rows(app_engine, row.id)
    assert [job.status for job in job_rows] == ["running"]
    # One attempt in total: the winner's, still active (ended_at NULL), on that job, epoch 1.
    attempts = _attempt_rows(app_engine, row.id)
    assert len(attempts) == 1
    assert attempts[0].job_id == job_rows[0].id
    assert attempts[0].attempt_no == 1
    assert attempts[0].lease_epoch == 1
    assert attempts[0].status == "claimed"
    assert attempts[0].ended_at is None
    # The winner's claim makes two versioned writes: the lease commit, then the clone record (same lease, no new
    # claim). Each put bumps state_version once. Refused writers raise before any write, so they add nothing.
    assert row.state_version == before.state_version + 2


def test_a_released_and_reclaimed_request_gets_a_higher_epoch_and_one_open_lease(
    app_engine: Engine, tmp_path: Path
) -> None:
    source = make_source_repo(tmp_path)
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", source, frozenset({project["slug"]}), clock)
    request_id = _request_row(app_engine, code).id

    _, first_token = queue.claim(code, "agent-0")
    assert _lease_rows(app_engine, request_id) == [(1, True)]

    # The agent release path: update_status to Pending closes the lease and the attempt through the store.
    released = queue.update_status(code, first_token, RequestState.PENDING)
    assert released.state == RequestState.PENDING
    assert _lease_rows(app_engine, request_id) == [(1, False)]
    assert [job.status for job in _job_rows(app_engine, request_id)] == ["queued"]

    _, second_token = queue.claim(code, "agent-0")
    leases_after = _lease_rows(app_engine, request_id)
    assert leases_after == [(1, False), (2, True)]
    first_epoch, second_epoch = leases_after[0][0], leases_after[1][0]
    assert second_epoch > first_epoch
    assert sum(1 for _, is_open in leases_after if is_open) == 1
    assert second_token != first_token

    # Still one job row; the second attempt is the active one and carries the new epoch.
    assert [job.status for job in _job_rows(app_engine, request_id)] == ["running"]
    attempts = _attempt_rows(app_engine, request_id)
    assert [(a.attempt_no, a.lease_epoch, a.status) for a in attempts] == [(1, 1, "released"), (2, 2, "claimed")]
    assert attempts[0].ended_at is not None
    assert attempts[1].ended_at is None


def test_the_runtime_role_cannot_update_the_claim_audit_row(app_engine: Engine, tmp_path: Path) -> None:
    source = make_source_repo(tmp_path)
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    queue_for(app_engine, tmp_path / "work", source, frozenset({project["slug"]}), Clock()).claim(code, "agent-0")

    with app_engine.connect() as conn:
        audit = conn.execute(
            select(audit_events.c.id, audit_events.c.outcome).where(
                audit_events.c.target_type == "request",
                audit_events.c.target_id == code,
                audit_events.c.action == "request.claim",
            )
        ).one()
    assert audit.outcome == "allowed"

    # Runtime role (app_engine) only. The owner role is not used here.
    with pytest.raises(DBAPIError) as info:
        with app_engine.begin() as conn:
            conn.execute(update(audit_events).where(audit_events.c.id == audit.id).values(outcome="denied"))
    assert sqlstate(info.value) == PRIVILEGE

    with app_engine.connect() as conn:
        outcome = conn.execute(select(audit_events.c.outcome).where(audit_events.c.id == audit.id)).scalar_one()
    assert outcome == "allowed"  # the refused UPDATE changed nothing


class _InjectedFailure(RuntimeError):
    """Raised by the injected fault after the claim rows are written, inside the same transaction."""


def _claim_residue(engine: Engine, project_id: Any, request_id: Any, code: str, holder: str) -> dict[str, int]:
    """Row counts of every table one claim writes, read only. Equal before and after a rolled-back claim."""

    def count(table: Any, *where: Any) -> int:
        with engine.connect() as conn:
            return int(conn.execute(select(func.count()).select_from(table).where(*where)).scalar_one())

    return {
        "agents": count(agents, agents.c.project_id == project_id, agents.c.name == holder),
        "agent_sessions": count(agent_sessions, agent_sessions.c.project_id == project_id),
        "jobs": count(jobs, jobs.c.request_id == request_id),
        "job_attempts": count(job_attempts, job_attempts.c.request_id == request_id),
        "leases": count(leases, leases.c.request_id == request_id),
        "platform_events": count(platform_events, platform_events.c.request_id == request_id),
        "claim_audit": count(
            audit_events,
            audit_events.c.target_type == "request",
            audit_events.c.target_id == code,
            audit_events.c.action == "request.claim",
        ),
    }


def test_a_failure_after_the_claim_write_rolls_back_every_row_of_the_claim(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T-B04 rollback: the claim transaction writes agent, session, job, attempt, lease and events, then a fault is
    injected before the commit. Nothing may remain, the request must be unchanged, no clone may exist, and a clean
    claim afterwards must still get epoch 1 (the failed claim consumed no epoch)."""
    source = make_source_repo(tmp_path)
    work = tmp_path / "work"
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    request_id = _request_row(app_engine, code).id
    before_row = _request_row(app_engine, code)
    before = _claim_residue(app_engine, project["id"], request_id, code, "agent-0")

    original_open_claim = PostgresRequestStore._open_claim

    def failing_open_claim(self: PostgresRequestStore, conn: Any, row: Any, lease: Any, epoch: int, now: Any) -> None:
        original_open_claim(self, conn, row, lease, epoch, now)  # the claim rows are written in the open transaction
        raise _InjectedFailure("injected after the claim write")

    monkeypatch.setattr(PostgresRequestStore, "_open_claim", failing_open_claim)
    queue = queue_for(app_engine, work, source, frozenset({project["slug"]}), Clock())

    with pytest.raises(_InjectedFailure):
        queue.claim(code, "agent-0")

    # Rolled back: no row of the claim survives, and the request is exactly as it was.
    assert _claim_residue(app_engine, project["id"], request_id, code, "agent-0") == before
    after_row = _request_row(app_engine, code)
    assert after_row.state == before_row.state
    assert after_row.state_version == before_row.state_version
    assert _lease_rows(app_engine, request_id) == []
    assert _job_rows(app_engine, request_id) == []
    assert _attempt_rows(app_engine, request_id) == []
    assert not (work / code).exists()  # the clone is created only after the lease commit, so none was made

    # The fault is gone: a clean claim wins with epoch 1, so the rolled-back attempt left no epoch or lease behind.
    monkeypatch.setattr(PostgresRequestStore, "_open_claim", original_open_claim)
    _, token = queue.claim(code, "agent-0")
    assert token
    assert _lease_rows(app_engine, request_id) == [(1, True)]
    attempts = _attempt_rows(app_engine, request_id)
    assert [(a.attempt_no, a.lease_epoch, a.status) for a in attempts] == [(1, 1, "claimed")]
    assert _claim_residue(app_engine, project["id"], request_id, code, "agent-0")["claim_audit"] == 1
