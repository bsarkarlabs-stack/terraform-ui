"""B.6, B.8 and stale-agent rules on real PostgreSQL 16 (runtime role sbe_app).

Covered: bounded retries, heartbeat timeout (a lost session keeps its claim until the lease ends), orphan clone
cleanup, restart recovery, stale and superseded agent tokens, transactional audit for every state change, and
rollback of a state change when its audit or revision write fails.
"""

from __future__ import annotations

import time
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from app.auth.identity import Identity
from app.config import AppSettings
from app.db.schema import agent_sessions, code_revisions, leases, platform_events, requests
from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.main import create_app
from app.services.request_queue import RequestQueue
from app.services.requests_db import create_request, dashboard_actor
from app.settings import McpSettings
from app.store.postgres_requests import PostgresRequestStore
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


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _new_request(engine: Engine, project: dict, target: dict) -> str:  # type: ignore[type-arg]
    user = make_user(engine, project, "requester")
    identity = Identity(user_id=user["id"], login=user["login"])
    with engine.begin() as conn:
        _, code, _ = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(identity),
            idempotency_key=f"rec-{user['login']}-key",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Recovery test",
            configuration=dict(GOOD_CONFIG),
        )
    return code


def _request_uuid(engine: Engine, code: str):  # type: ignore[no-untyped-def]
    with engine.connect() as conn:
        return conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()


def _events(engine: Engine, code: str, event_type: str) -> int:
    request_id = _request_uuid(engine, code)
    with engine.connect() as conn:
        return len(
            conn.execute(
                select(platform_events.c.id).where(
                    platform_events.c.request_id == request_id, platform_events.c.event_type == event_type
                )
            ).all()
        )


def test_t_b6_05_expired_claims_retry_a_bounded_number_of_times_then_the_request_fails(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", source, frozenset({project["slug"]}), clock, max_attempts=3)

    for attempt in range(3):
        queue.claim(code, f"agent-retry-{attempt}")
        clock.advance(PAST_EXPIRY)
        queue.sweep_all()

    final = PostgresRequestStore(app_engine).get(code)
    assert final is not None and final.state == RequestState.FAILED
    assert final.attempts == 3
    assert _events(app_engine, code, "request.retry_queued") == 2  # two retries, then Failed
    with pytest.raises(LeaseError):
        queue.claim(code, "agent-after-limit")


def test_t_b6_06_agent_releases_count_toward_the_limit_so_no_retry_loop_can_start(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", source, frozenset({project["slug"]}), clock, max_attempts=2)

    for attempt in range(2):
        _, token = queue.claim(code, f"agent-release-{attempt}")
        queue.update_status(code, token, RequestState.PENDING)
    with pytest.raises(LeaseError, match="Retry limit"):
        queue.claim(code, "agent-release-third")


def test_t_b6_07_heartbeat_timeout_marks_the_session_lost_but_keeps_the_claim_until_the_lease_ends(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    clock = Clock()
    queue = queue_for(
        app_engine,
        tmp_path / "work",
        source,
        frozenset({project["slug"]}),
        clock,
        heartbeat_timeout=timedelta(seconds=120),
    )
    _, token = queue.claim(code, "agent-quiet")

    clock.advance(timedelta(seconds=200))  # no heartbeat for longer than the timeout, lease still valid
    result = queue.sweep_all()
    assert result["lost_sessions"] >= 1
    record = PostgresRequestStore(app_engine).get(code)
    assert record is not None and record.state == RequestState.CLAIMED and record.lease is not None
    assert _session_status(app_engine, code) == "lost"
    assert _events(app_engine, code, "agent.lost") == 1

    # The agent comes back and says so: the session is active again, and the claim is still the same.
    queue.heartbeat(code, token)
    assert _session_status(app_engine, code) == "active"


def _session_status(engine: Engine, code: str) -> str:
    request_id = _request_uuid(engine, code)
    with engine.connect() as conn:
        return str(
            conn.execute(
                select(agent_sessions.c.status)
                .join(leases, leases.c.agent_session_id == agent_sessions.c.id)
                .where(leases.c.request_id == request_id, leases.c.released_at.is_(None))
            ).scalar_one()
        )


def test_t_b6_08_orphan_clone_folders_are_removed_but_active_claims_and_diffs_are_kept(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    work = tmp_path / "work"
    queue = queue_for(app_engine, work, source, frozenset({project["slug"]}), Clock())
    queue.claim(code, "agent-live")

    orphan = work / "req-orphan01"
    orphan.mkdir(parents=True)
    (orphan / "leftover.txt").write_text("from a crashed run", encoding="utf-8")
    (work / "_diffs").mkdir(exist_ok=True)
    (work / "_diffs" / "req-keep.patch").write_text("history", encoding="utf-8")

    result = queue.sweep_all()
    assert result["orphans_removed"] >= 1
    assert not orphan.exists()
    assert (work / code).is_dir()  # the live claim keeps its clone
    assert (work / "_diffs" / "req-keep.patch").exists()  # diffs are history, never removed


def test_t_b6_09_restart_keeps_the_claim_and_the_agent_can_still_submit(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    work = tmp_path / "work"
    clock = Clock()
    first = queue_for(app_engine, work, source, frozenset({project["slug"]}), clock)
    _, token = first.claim(code, "agent-restart")

    # The API restarts: a new queue and store read everything from PostgreSQL.
    restarted: RequestQueue = queue_for(app_engine, work, source, frozenset({project["slug"]}), clock)
    (work / code / "subnet.tf").write_text('resource "aws_subnet" "new" {}\n', encoding="utf-8")
    submitted = restarted.submit_code_diff(code, token)
    assert submitted.state == RequestState.CODE_READY
    assert submitted.changed_files == ("subnet.tf",)


def test_t_b4_07_stale_and_superseded_tokens_cannot_submit_or_release(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    clock = Clock()
    work = tmp_path / "work"
    queue = queue_for(app_engine, work, source, frozenset({project["slug"]}), clock)

    _, old_token = queue.claim(code, "agent-old")
    clock.advance(PAST_EXPIRY)
    queue.sweep_all()  # the first agent's lease ran out
    _, new_token = queue.claim(code, "agent-new")

    (work / code / "subnet.tf").write_text('resource "aws_subnet" "x" {}\n', encoding="utf-8")
    with pytest.raises(LeaseError, match="does not match"):
        queue.submit_code_diff(code, old_token)
    with pytest.raises(LeaseError, match="does not match"):
        queue.update_status(code, old_token, RequestState.PENDING)

    # The current agent is unaffected by the stale attempts.
    assert queue.submit_code_diff(code, new_token).state == RequestState.CODE_READY


def test_t_b8_01_every_state_change_writes_its_audit_row(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    clock = Clock()
    work = tmp_path / "work"
    queue = queue_for(app_engine, work, source, frozenset({project["slug"]}), clock)

    _, token = queue.claim(code, "agent-audit")
    queue.update_status(code, token, RequestState.PENDING)
    _, token = queue.claim(code, "agent-audit")
    (work / code / "subnet.tf").write_text('resource "aws_subnet" "a" {}\n', encoding="utf-8")
    queue.submit_code_diff(code, token)
    assert audit_actions(app_engine, code) == [
        "request.create",
        "request.claim",
        "request.release",
        "request.claim",
        "lease.release",  # LEASE-1: the coding lease closes at submit, in the same transaction
        "request.submit",
    ]


def test_t_b8_02_expiry_is_audited_too(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", source, frozenset({project["slug"]}), clock)
    queue.claim(code, "agent-expire")
    clock.advance(PAST_EXPIRY)
    queue.sweep_all()
    assert audit_actions(app_engine, code) == ["request.create", "request.claim", "lease.expire"]


def test_t_b8_03_a_failed_audit_or_revision_write_rolls_the_state_change_back(
    app_engine: Engine, tmp_path: Path, source: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    work = tmp_path / "work"
    queue = queue_for(app_engine, work, source, frozenset({project["slug"]}), Clock())
    _, token = queue.claim(code, "agent-rollback")
    (work / code / "subnet.tf").write_text('resource "aws_subnet" "r" {}\n', encoding="utf-8")

    # The audit write of the submission fails after the revision row was written in the same transaction.
    def broken_audit(*args: object, **kwargs: object) -> None:
        raise RuntimeError("simulated database failure")

    monkeypatch.setattr("app.store.postgres_requests.audit_record", broken_audit)
    with pytest.raises(RuntimeError, match="simulated"):
        queue.submit_code_diff(code, token)

    record = PostgresRequestStore(app_engine).get(code)
    assert record is not None and record.state == RequestState.CLAIMED  # the state did not move
    assert "request.submit" not in audit_actions(app_engine, code)
    request_id = _request_uuid(app_engine, code)
    with app_engine.connect() as conn:
        revisions = conn.execute(select(code_revisions.c.id).where(code_revisions.c.request_id == request_id)).all()
    assert revisions == []


def test_t_b05_01_startup_lifespan_returns_an_expired_claim_to_pending(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    """A claim whose lease ran out before the restart is recovered by the first pass of the app lifespan."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    work = tmp_path / "work"
    stale = Clock()
    stale.advance(-(TTL + timedelta(minutes=1)))  # the claim was made a while ago: its lease is already over
    queue = queue_for(app_engine, work, source, frozenset({project["slug"]}), stale)
    queue.claim(code, "agent-startup")
    store = PostgresRequestStore(app_engine)
    claimed = store.get(code)
    assert claimed is not None and claimed.state == RequestState.CLAIMED

    mcp = McpSettings(
        token=None,
        projects=frozenset({project["slug"]}),
        work_dir=work,
        source_repo=None,
        lease_ttl=TTL,
        seed_demo=False,
    )
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login="startup-recovery",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        discovery_minutes=0,
    )
    app = create_app(mcp, app_settings=settings, engine=app_engine)
    with TestClient(app):
        # The first recovery pass runs as a task right after startup. Wait for its state change, bounded.
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            current = store.get(code)
            if current is not None and current.state == RequestState.PENDING and not (work / code).exists():
                break
            time.sleep(0.05)

    final = store.get(code)
    assert final is not None and final.state == RequestState.PENDING and final.lease is None
    assert not (work / code).exists()  # the expired claim's clone is removed with it
    assert audit_actions(app_engine, code)[-1] == "lease.expire"
    assert _events(app_engine, code, "request.retry_queued") == 1


def _close_leases_left_open_by_earlier_tests(engine: Engine, work: Path, source: Path, project_slug: str) -> None:
    """Closes every lease that earlier tests left open in the shared database.

    The database is created once per session and sweep_all() is a platform-wide pass over every project (B.6), so a
    count of its recoveries includes claims made by other tests. test_t_b8_03 deliberately keeps its claim open after
    a refused submit (its state stays CLAIMED), so that lease is still live when this test moves its clock forward and
    the sweep would count it. One pass at a clock far enough ahead closes every lease opened so far. The counts this
    test then reads describe only its own request.
    """
    drain = Clock()
    drain.advance(timedelta(days=1))
    queue_for(engine, work, source, frozenset({project_slug}), drain).sweep_all()


def test_t_b05_02_an_agent_reported_failure_is_not_retried_by_the_sweep(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    """Decision (PM, B05 retry): retries happen only on lease expiry, bounded by max attempts. A Failed state the
    agent reports is terminal: no sweep moves it back to Pending and no retry is queued."""
    project = make_project(app_engine)
    _close_leases_left_open_by_earlier_tests(app_engine, tmp_path / "work", source, project["slug"])
    target = make_target(app_engine, project)
    code = _new_request(app_engine, project, target)
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", source, frozenset({project["slug"]}), clock, max_attempts=3)
    _, token = queue.claim(code, "agent-reported-failure")
    queue.update_status(code, token, RequestState.FAILED)

    clock.advance(PAST_EXPIRY)  # well past the lease window the claim had
    recovered = [queue.sweep_all()["recovered"] for _ in range(2)]

    final = PostgresRequestStore(app_engine).get(code)
    assert recovered == [0, 0]
    assert final is not None and final.state == RequestState.FAILED and final.lease is None
    assert final.attempts == 1
    assert _events(app_engine, code, "request.failed") == 1
    assert _events(app_engine, code, "request.retry_queued") == 0
    assert "lease.expire" not in audit_actions(app_engine, code)
