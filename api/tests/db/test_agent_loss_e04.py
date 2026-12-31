"""T-E04 (simulated agent loss) on real disposable PostgreSQL 16, runtime role sbe_app.

A killed worker is a queue object that is dropped while it holds a lease; an API restart is a new queue and store
that read everything from the database. Time is a test clock. No Cursor, cloud or deployment service is used.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, insert, select

from app.auth.identity import Identity
from app.db.schema import (
    code_revisions,
    job_attempts,
    jobs,
    leases,
    platform_events,
    request_events,
    requests,
)
from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.integrations.interfaces import NotConfiguredDeploymentResult, NotConfiguredError
from app.services.agent_loss import check_timeline, load_timeline, recovery_row_counts
from app.services.background_executor import NotConfigured, StartOutcome, offer_queued_job
from app.services.request_queue import RequestQueue
from app.services.requests_db import create_request, dashboard_actor
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import new_project, new_request, new_target, new_user
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    TTL,
    Clock,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)

PAST_EXPIRY = TTL + timedelta(minutes=1)


@pytest.fixture(autouse=True)
def _local_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # Local mode with no inventory skips the VPC check; this file tests recovery, not subnet rules.
    monkeypatch.setenv("APP_ENV", "local")


class World:
    """One disposable request, its source repository and a clock. restart() returns a fresh queue."""

    def __init__(self, engine: Engine, tmp_path: Path) -> None:
        self.engine = engine
        self.source = make_source_repo(tmp_path)
        self.work = tmp_path / "work"
        self.clock = Clock()
        self.project = make_project(engine)
        target = make_target(engine, self.project)
        user = make_user(engine, self.project, "requester")
        with engine.begin() as conn:
            _, self.code, _ = create_request(
                conn,
                project_id=self.project["id"],
                actor=dashboard_actor(Identity(user_id=user["id"], login=user["login"])),
                idempotency_key=f"e04-{user['login']}",
                target_key=target["key"],
                operation="create",
                resource_type="aws_subnet",
                summary="Agent loss test",
                configuration=dict(GOOD_CONFIG),
            )
            self.request_id = uuid.UUID(
                str(conn.execute(select(requests.c.id).where(requests.c.code == self.code)).scalar_one())
            )

    def restart(self) -> RequestQueue:
        return queue_for(self.engine, self.work, self.source, frozenset({self.project["slug"]}), self.clock)

    def record(self) -> Any:
        found = PostgresRequestStore(self.engine, clock=self.clock).get(self.code)
        assert found is not None
        return found

    def edit(self, name: str) -> None:
        (self.work / self.code / f"{name}.tf").write_text(f"# benign fixture change {name}\n", encoding="utf-8")

    def rows(self, table: Any, *columns: Any) -> list[tuple[Any, ...]]:
        with self.engine.connect() as conn:
            query = select(*columns).where(table.c.request_id == self.request_id).order_by(table.c.id)
            return [tuple(row) for row in conn.execute(query).all()]

    def events(self) -> list[tuple[int, str]]:
        return self.rows(platform_events, platform_events.c.id, platform_events.c.event_type)  # type: ignore[return-value]

    def snapshot(self) -> tuple[Any, ...]:
        record = self.record()
        return (
            record.state,
            record.version,
            record.lease,
            self.events(),
            self.rows(job_attempts, job_attempts.c.status),
            self.rows(leases, leases.c.fencing_epoch, leases.c.release_reason),
            self.rows(code_revisions, code_revisions.c.diff_sha256),
        )

    def assert_one_accepted_diff(self) -> None:
        revisions = self.rows(code_revisions, code_revisions.c.diff_sha256)
        assert len(revisions) == 1
        patch = (self.work / "_diffs" / f"{self.code}.patch").read_bytes()
        assert hashlib.sha256(patch).hexdigest() == revisions[0][0]


def _assert_stale(queue: RequestQueue, code: str, token: str) -> None:
    calls = (
        lambda: queue.get_configuration(code, token),
        lambda: queue.heartbeat(code, token),
        lambda: queue.report_progress(code, token, "still here", 50),
        lambda: queue.submit_code_diff(code, token),
        lambda: queue.update_status(code, token, RequestState.PENDING),
    )
    for call in calls:
        with pytest.raises(LeaseError):
            call()


@pytest.mark.simulated
def test_t_e04_01_killed_worker_is_recovered_after_restart_and_one_diff_is_accepted(
    app_engine: Engine, tmp_path: Path
) -> None:
    world = World(app_engine, tmp_path)
    first = world.restart()
    _, dead_token = first.claim(world.code, "agent-killed")
    first.heartbeat(world.code, dead_token)
    world.edit("half_done")
    del first  # the worker and the API process are gone

    # Restart inside the lease: the silent session is marked lost, the claim and clone are kept.
    world.clock.advance(timedelta(seconds=200))
    world.restart().sweep_all()
    assert world.record().state == RequestState.CLAIMED
    assert (world.work / world.code).is_dir()
    assert [kind for _, kind in world.events()].count("agent.lost") == 1

    # Restart after the lease ran out: recovered once; a second pass changes nothing.
    world.clock.advance(PAST_EXPIRY)
    api = world.restart()
    api.sweep_all()
    assert world.record().state == RequestState.PENDING
    assert world.record().lease is None
    assert not (world.work / world.code).exists()
    recovered = world.snapshot()
    world.restart().sweep_all()
    assert world.snapshot() == recovered

    _, token = api.claim(world.code, "agent-replacement")
    world.edit("replacement")
    before = world.snapshot()
    _assert_stale(api, world.code, dead_token)
    assert world.snapshot() == before

    assert api.submit_code_diff(world.code, token).state == RequestState.CODE_READY
    accepted = world.snapshot()
    _assert_stale(world.restart(), world.code, dead_token)
    _assert_stale(world.restart(), world.code, token)
    assert world.snapshot() == accepted
    world.assert_one_accepted_diff()

    closed = world.rows(leases, leases.c.fencing_epoch, leases.c.release_reason)
    assert sorted(closed) == [(1, "expired"), (2, "submitted")]
    attempts = world.rows(job_attempts, job_attempts.c.attempt_no, job_attempts.c.lease_epoch, job_attempts.c.status)
    assert sorted(attempts, key=lambda row: row[1]) == [
        (1, 1, "expired"),
        (2, 2, "succeeded"),
    ]
    events = world.events()
    ids = [event_id for event_id, _ in events]
    assert ids == sorted(set(ids))
    timeline = [kind for _, kind in events]
    expected = [
        "request.claimed",
        "attempt.started",
        "agent.lost",
        "lease.expired",
        "request.retry_queued",
        "request.claimed",
        "attempt.started",
        "request.diff_submitted",
    ]
    assert [kind for kind in timeline if kind in expected] == expected
    assert [to for (to,) in world.rows(request_events, request_events.c.to_state)][-4:] == [
        "Claimed",
        "Pending",
        "Claimed",
        "CodeReady",
    ]


@pytest.mark.simulated
def test_t_e04_02_a_worker_that_loses_its_lease_during_submit_cannot_touch_the_accepted_diff(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = World(app_engine, tmp_path)
    slow = world.restart()
    other = world.restart()  # a second API process
    _, stale_token = slow.claim(world.code, "agent-slow")
    world.edit("slow")
    collect = slow._workspaces.collect_diff

    def collect_then_lose_the_lease(request_id: str) -> tuple[tuple[str, ...], str]:
        collected = collect(request_id)
        world.clock.advance(PAST_EXPIRY)
        _, token = other.claim(world.code, "agent-fast")
        world.edit("fast")
        other.submit_code_diff(world.code, token)
        return collected

    monkeypatch.setattr(slow._workspaces, "collect_diff", collect_then_lose_the_lease)
    with pytest.raises(LeaseError):
        slow.submit_code_diff(world.code, stale_token)

    assert world.record().state == RequestState.CODE_READY
    assert world.record().changed_files == ("fast.tf",)
    world.assert_one_accepted_diff()


def _send_to_correction(world: World) -> None:
    queue = world.restart()
    _, token = queue.claim(world.code, "agent-first")
    world.edit("first")
    queue.submit_code_diff(world.code, token)
    store = PostgresRequestStore(world.engine, clock=world.clock)
    store.put(world.record().with_changes(state=RequestState.NEEDS_CORRECTION))


def test_t_e04_03_a_failed_reclaim_leaves_the_request_in_needs_correction(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = World(app_engine, tmp_path)
    _send_to_correction(world)
    queue = world.restart()

    def clone_fails(request_id: str) -> str:
        raise OSError("simulated clone failure")

    monkeypatch.setattr(queue._workspaces, "create", clone_fails)
    with pytest.raises(OSError, match="simulated"):
        queue.claim(world.code, "agent-correct")

    assert world.record().state == RequestState.NEEDS_CORRECTION
    assert world.record().lease is None


def test_t_e04_04_a_lost_reclaim_takes_a_new_epoch_and_the_old_worker_is_refused(
    app_engine: Engine, tmp_path: Path
) -> None:
    world = World(app_engine, tmp_path)
    _send_to_correction(world)
    _, lost_token = world.restart().claim(world.code, "agent-correct")
    world.clock.advance(PAST_EXPIRY)
    api = world.restart()
    api.sweep_all()
    # The allowed transitions give an expired claim only Pending or Failed; the first revision stays.
    assert world.record().state == RequestState.PENDING
    api.claim(world.code, "agent-next")
    _assert_stale(api, world.code, lost_token)
    assert sorted(epoch for (epoch,) in world.rows(leases, leases.c.fencing_epoch)) == [1, 2, 3]
    assert len(world.rows(code_revisions, code_revisions.c.diff_sha256)) == 1


@pytest.mark.simulated
def test_t_e04_05_recovery_requeues_manual_work_only_and_background_work_stays_reserved(
    app_engine: Engine, tmp_path: Path
) -> None:
    world = World(app_engine, tmp_path)
    with app_engine.begin() as conn:
        project_id = new_project(conn)
        background = new_request(
            conn, project_id, new_target(conn, project_id), user_id=new_user(conn), execution_mode="background_agent"
        )
        conn.execute(
            insert(jobs).values(
                project_id=project_id, request_id=background, execution_mode="background_agent", status="queued"
            )
        )
    world.restart().claim(world.code, "agent-manual")
    world.clock.advance(PAST_EXPIRY)
    world.restart().sweep_all()

    with app_engine.begin() as conn:
        assert offer_queued_job(conn, world.project["id"], world.request_id, NotConfigured()) is None
        outcome = offer_queued_job(conn, project_id, background, NotConfigured())
        assert outcome == StartOutcome(started=False, reason="NotConfigured")
        attempts = conn.execute(select(job_attempts.c.id).where(job_attempts.c.request_id == background)).all()
        job = conn.execute(select(jobs.c.status, jobs.c.execution_mode).where(jobs.c.request_id == background)).one()
    assert attempts == []
    assert tuple(job) == ("queued", "background_agent")
    assert world.rows(jobs, jobs.c.status, jobs.c.execution_mode) == [("queued", "manual_ide")]
    # The external result is unavailable and says so; recovery never invents one.
    with pytest.raises(NotConfiguredError, match="not configured"):
        NotConfiguredDeploymentResult().read(world.code)


@pytest.mark.simulated
def test_t_e04_06_recovery_timeline_is_read_from_committed_platform_events(app_engine: Engine, tmp_path: Path) -> None:
    """The reader that backs GET .../recovery-timeline reads the rows the queue committed, in event ID order."""
    world = World(app_engine, tmp_path)
    world.restart().claim(world.code, "agent-timeline")
    world.clock.advance(timedelta(seconds=200))
    world.restart().sweep_all()
    world.clock.advance(PAST_EXPIRY)
    world.restart().sweep_all()

    project_id = world.project["id"]
    with app_engine.connect() as conn:
        timeline = load_timeline(conn, project_id, world.request_id)
        counts = recovery_row_counts(conn, project_id, world.request_id)
        other_project = load_timeline(conn, uuid.uuid4(), world.request_id)

    ids = [event.event_id for event in timeline]
    assert ids == sorted(set(ids))
    expected = ["request.claimed", "attempt.started", "agent.lost", "lease.expired", "request.retry_queued"]
    assert [event.event_type for event in timeline if event.event_type in expected] == expected
    assert check_timeline(timeline) == []
    assert counts == {"leases": {"expired": 1}, "job_attempts": {"expired": 1}, "code_revisions": 0}
    assert other_project == []
