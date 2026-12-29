"""Request and lease lifecycle (docs/design/database.md, "Request and lease lifecycle", items 1 to 7) on PostgreSQL 16.

Covered: submit closes the coding lease with release reason "submitted" and ends the job as succeeded (never
queued); a stale token is refused on every write after submit with no state change; a CodeReady request never
returns to Pending and is never requeued when time passes; a correction claim gets a fresh lease with a higher
fencing epoch and the old token is refused; at most one open job per request.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, select, update
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity
from app.db.schema import code_revisions, job_attempts, jobs, leases, platform_events, request_events, requests
from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.services.request_queue import RequestQueue
from app.services.requests_db import create_request, dashboard_actor
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import new_job, sqlstate
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    TTL,
    Clock,
    audit_actions,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)

PAST_EXPIRY = TTL + timedelta(minutes=1)
OPEN_JOB = ("queued", "running")


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


@dataclass
class Lifecycle:
    engine: Engine
    queue: RequestQueue
    store: PostgresRequestStore
    clock: Clock
    project: dict[str, Any]
    code: str
    work: Path


def _new_request(engine: Engine, project: dict[str, Any], target: dict[str, Any]) -> str:
    user = make_user(engine, project, "requester")
    identity = Identity(user_id=user["id"], login=user["login"])
    with engine.begin() as conn:
        _, code, _ = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(identity),
            idempotency_key=f"lc-{user['login']}-key",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Lifecycle test",
            configuration=dict(GOOD_CONFIG),
        )
    return code


def _start(engine: Engine, tmp_path: Path, source: Path) -> Lifecycle:
    project = make_project(engine)
    target = make_target(engine, project)
    code = _new_request(engine, project, target)
    clock = Clock()
    work = tmp_path / "work"
    queue = queue_for(engine, work, source, frozenset({project["slug"]}), clock)
    return Lifecycle(engine, queue, PostgresRequestStore(engine, clock=clock), clock, project, code, work)


def _submit(life: Lifecycle, holder: str) -> str:
    """Claim, write one change in the clone, submit. Returns the token of the claim that submitted."""
    _, token = life.queue.claim(life.code, holder)
    (life.work / life.code / "subnet.tf").write_text(f'resource "aws_subnet" "{holder}" {{}}\n', encoding="utf-8")
    life.queue.submit_code_diff(life.code, token)
    return token


def _request_id(life: Lifecycle) -> uuid.UUID:
    with life.engine.connect() as conn:
        return uuid.UUID(str(conn.execute(select(requests.c.id).where(requests.c.code == life.code)).scalar_one()))


def _count(life: Lifecycle, table: Any, *conditions: Any) -> int:
    rid = _request_id(life)
    with life.engine.connect() as conn:
        return int(
            conn.execute(
                select(func.count()).select_from(table).where(table.c.request_id == rid, *conditions)
            ).scalar_one()
        )


def _open_jobs(life: Lifecycle) -> int:
    return _count(life, jobs, jobs.c.status.in_(OPEN_JOB))


def _snapshot(life: Lifecycle) -> dict[str, Any]:
    """Everything a stale write could change: state, version, lease, audit, events, revisions, jobs."""
    record = life.store.get(life.code)
    assert record is not None
    rid = _request_id(life)
    with life.engine.connect() as conn:
        job_statuses = sorted(conn.execute(select(jobs.c.status).where(jobs.c.request_id == rid)).scalars().all())
    return {
        "state": record.state.value,
        "version": record.version,
        "lease": record.lease,
        "audit": audit_actions(life.engine, life.code),
        "events": _count(life, platform_events),
        "revisions": _count(life, code_revisions),
        "leases": _count(life, leases),
        "jobs": job_statuses,
    }


def _send_to_correction(life: Lifecycle) -> None:
    """The platform (not the agent) asks for a correction of a CodeReady request."""
    record = life.store.get(life.code)
    assert record is not None
    life.store.put(record.with_changes(state=RequestState.NEEDS_CORRECTION))


def test_t_lc_01_submit_closes_the_lease_and_ends_the_job_as_succeeded(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    life = _start(app_engine, tmp_path, source)
    _submit(life, "agent-lc01")

    record = life.store.get(life.code)
    assert record is not None
    assert record.state == RequestState.CODE_READY
    assert record.lease is None
    rid = _request_id(life)
    with app_engine.connect() as conn:
        lease_rows = conn.execute(
            select(leases.c.released_at, leases.c.release_reason).where(leases.c.request_id == rid)
        ).all()
        assert len(lease_rows) == 1
        assert lease_rows[0].released_at is not None
        assert lease_rows[0].release_reason == "submitted"

        attempts = conn.execute(
            select(job_attempts.c.status, job_attempts.c.end_reason, job_attempts.c.ended_at).where(
                job_attempts.c.request_id == rid
            )
        ).all()
        assert [(a.status, a.end_reason) for a in attempts] == [("succeeded", "submitted")]
        assert attempts[0].ended_at is not None

        job_rows = conn.execute(select(jobs.c.status, jobs.c.finished_at).where(jobs.c.request_id == rid)).all()
        assert [j.status for j in job_rows] == ["succeeded"]
        assert job_rows[0].finished_at is not None
        assert "queued" not in [j.status for j in job_rows]

        revisions = conn.execute(select(code_revisions.c.diff_sha256).where(code_revisions.c.request_id == rid)).all()
        assert len(revisions) == 1
        assert revisions[0].diff_sha256 is not None

        to_states = set(
            conn.execute(select(request_events.c.to_state).where(request_events.c.request_id == rid)).scalars().all()
        )
    # Coding success is not deployment success: no deployed, validated or completed state, no deployment column.
    assert "CodeReady" in to_states
    assert to_states.isdisjoint({"Validated", "Completed"})
    assert not any("deploy" in column or "apply" in column for column in requests.c.keys())
    assert audit_actions(app_engine, life.code) == [
        "request.create",
        "request.claim",
        "lease.release",
        "request.submit",
    ]


def test_t_lc_02_the_old_token_is_refused_on_every_write_after_submit(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    life = _start(app_engine, tmp_path, source)
    token = _submit(life, "agent-lc02")
    before = _snapshot(life)

    refused: list[Callable[[], object]] = [
        lambda: life.queue.heartbeat(life.code, token),
        lambda: life.queue.report_progress(life.code, token, "still working", 50),
        lambda: life.queue.submit_code_diff(life.code, token),
        lambda: life.queue.update_status(life.code, token, RequestState.PENDING),
    ]
    for attempt in refused:
        with pytest.raises(LeaseError, match="No active lease"):
            attempt()
    assert _snapshot(life) == before


def test_t_lc_03_a_codeready_request_stays_codeready_when_time_passes(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    life = _start(app_engine, tmp_path, source)
    _submit(life, "agent-lc03")
    before = _snapshot(life)

    # The lease closed at submit, so no open lease can expire on this request. Time passing changes nothing.
    life.clock.advance(PAST_EXPIRY)
    life.queue.sweep_all()

    assert _snapshot(life) == before
    record = life.store.get(life.code)
    assert record is not None
    assert record.state == RequestState.CODE_READY
    assert record.diff_ref is not None
    assert before["revisions"] == 1
    assert before["jobs"] == ["succeeded"]


def test_t_lc_04_correction_claim_gets_a_higher_epoch_and_refuses_the_old_token(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    life = _start(app_engine, tmp_path, source)
    old_token = _submit(life, "agent-first")
    _send_to_correction(life)
    _, new_token = life.queue.claim(life.code, "agent-correct")

    rid = _request_id(life)
    with app_engine.connect() as conn:
        epochs = conn.execute(
            select(leases.c.fencing_epoch, leases.c.released_at, leases.c.release_reason)
            .where(leases.c.request_id == rid)
            .order_by(leases.c.fencing_epoch)
        ).all()
        request_epoch = conn.execute(select(requests.c.fencing_epoch).where(requests.c.id == rid)).scalar_one()
    assert len(epochs) == 2
    old, new = epochs
    assert new.fencing_epoch > old.fencing_epoch
    assert request_epoch == new.fencing_epoch
    assert new.released_at is None
    assert old.release_reason == "submitted"  # the closed lease is never reopened

    stale: list[Callable[[], object]] = [
        lambda: life.queue.heartbeat(life.code, old_token),
        lambda: life.queue.report_progress(life.code, old_token, "old agent", None),
        lambda: life.queue.submit_code_diff(life.code, old_token),
        lambda: life.queue.update_status(life.code, old_token, RequestState.PENDING),
    ]
    for attempt in stale:
        with pytest.raises(LeaseError, match="does not match"):
            attempt()
    # The fresh token works.
    assert life.queue.heartbeat(life.code, new_token).state == RequestState.CLAIMED


def test_t_lc_05_at_most_one_open_job_per_request(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    life = _start(app_engine, tmp_path, source)
    _submit(life, "agent-lc05a")
    assert _open_jobs(life) == 0

    _send_to_correction(life)
    life.queue.claim(life.code, "agent-lc05b")
    assert _open_jobs(life) == 1
    assert _count(life, jobs) == 2  # the succeeded job of the first claim and the running job of the correction

    rid = _request_id(life)
    with pytest.raises(IntegrityError) as refused:
        with app_engine.begin() as conn:
            new_job(conn, life.project["id"], rid, "queued")
    assert sqlstate(refused.value) == "23505"
    assert _open_jobs(life) == 1


def _reopen_legacy_lease(life: Lifecycle) -> None:
    """Recreate the state written before LEASE-1 closed leases at submit: CodeReady with the coding lease open."""
    rid = _request_id(life)
    with life.engine.begin() as conn:
        conn.execute(update(leases).where(leases.c.request_id == rid).values(released_at=None, release_reason=None))
        conn.execute(
            update(job_attempts)
            .where(job_attempts.c.request_id == rid)
            .values(status="running", ended_at=None, end_reason=None)
        )
        conn.execute(update(jobs).where(jobs.c.request_id == rid).values(status="running", finished_at=None))


def test_t_lc_06_an_expired_lease_on_a_codeready_request_closes_without_requeue(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    life = _start(app_engine, tmp_path, source)
    token = _submit(life, "agent-lc06")
    _reopen_legacy_lease(life)
    assert _open_jobs(life) == 1
    before = life.store.get(life.code)
    assert before is not None
    assert before.lease is not None
    revisions_before = _count(life, code_revisions)
    events_before = _count(life, request_events)

    life.clock.advance(PAST_EXPIRY)
    life.queue.sweep_all()

    after = life.store.get(life.code)
    assert after is not None
    assert after.state == RequestState.CODE_READY  # never Pending, never Failed
    assert after.lease is None
    assert after.diff_ref == before.diff_ref
    assert after.diff_sha256 == before.diff_sha256
    assert _count(life, code_revisions) == revisions_before == 1
    assert _count(life, request_events) == events_before  # no state change event
    assert _open_jobs(life) == 0
    rid = _request_id(life)
    with app_engine.connect() as conn:
        lease_rows = conn.execute(
            select(leases.c.released_at, leases.c.release_reason).where(leases.c.request_id == rid)
        ).all()
        attempts = conn.execute(
            select(job_attempts.c.status, job_attempts.c.end_reason).where(job_attempts.c.request_id == rid)
        ).all()
        job_statuses = conn.execute(select(jobs.c.status).where(jobs.c.request_id == rid)).scalars().all()
    assert [(row.released_at is not None, row.release_reason) for row in lease_rows] == [(True, "expired")]
    assert [(a.status, a.end_reason) for a in attempts] == [("succeeded", "expired")]
    assert list(job_statuses) == ["succeeded"]  # not queued
    assert audit_actions(app_engine, life.code)[-1] == "lease.expire"
    # The old token is refused after the lease has closed.
    with pytest.raises(LeaseError, match="No active lease"):
        life.queue.heartbeat(life.code, token)
