"""B.4 and B.6 on real PostgreSQL 16: the request queue on the PostgreSQL store. Covers concurrent claims, expired
lease recovery, release, submitted code revisions, history, restart durability and project scope.

The workspace clones a local Git repository created by the test (no network, no real source)."""

from __future__ import annotations

import os
import subprocess
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, insert, select, text

from app.auth.identity import Identity
from app.db.schema import (
    code_revisions,
    job_attempts,
    jobs,
    leases,
    project_memberships,
    projects,
    request_events,
    targets,
)
from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.services.request_queue import RequestQueue, ScopeError
from app.services.requests_db import create_request, dashboard_actor
from app.services.workspace import Workspaces
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import insert_user, uid

TTL = timedelta(minutes=15)
STACK_FILE = "stack/main.tf"
BASE_TF = 'resource "aws_subnet" "app" {\n  cidr_block = "10.10.3.0/24"\n}\n'


def _git(cwd: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "sbe-test",
        "GIT_AUTHOR_EMAIL": "sbe-test@example.invalid",
        "GIT_COMMITTER_NAME": "sbe-test",
        "GIT_COMMITTER_EMAIL": "sbe-test@example.invalid",
    }
    # Test-only helper: fixed "git" with arguments written in this file, never user input.
    result = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env)  # noqa: S603, S607
    return result.stdout


@pytest.fixture
def source_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    (repo / "stack").mkdir(parents=True)
    (repo / STACK_FILE).write_text(BASE_TF, encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    return repo


class Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now


def _project_with_request(engine: Engine) -> dict[str, Any]:
    slug = f"proj-{uid()}"
    login = f"user-{uid()}"
    user_id = insert_user(login, "B4")
    with engine.begin() as conn:
        project_id = conn.execute(insert(projects).values(slug=slug, name="B4").returning(projects.c.id)).scalar_one()
        conn.execute(insert(project_memberships).values(project_id=project_id, user_id=user_id, role="requester"))
        target_id = conn.execute(
            insert(targets)
            .values(project_id=project_id, key="unified-uat", label="UAT", environment="uat", region_label="mock")
            .returning(targets.c.id)
        ).scalar_one()
        request_id, code, _ = create_request(
            conn,
            project_id=project_id,
            actor=dashboard_actor(Identity(user_id=user_id, login=login)),
            idempotency_key=f"store-{uid()}-key",
            target_key="unified-uat",
            operation="create",
            resource_type="aws_subnet",
            summary="Store test",
            configuration={
                "vpc_id": "vpc-mock-01",
                "subnet_name": "app-private-a",
                "cidr_block": "10.10.3.0/24",
                "availability_zone": "mock-az-a",
                "route_table_id": "rtb-mock-private",
            },
        )
    return {"slug": slug, "project_id": project_id, "target_id": target_id, "code": code, "request_id": request_id}


def _queue(engine: Engine, work: Path, source: Path, slugs: frozenset[str], clock: Clock) -> RequestQueue:
    return RequestQueue(
        store=PostgresRequestStore(engine, clock=clock),
        workspaces=Workspaces(work, str(source)),
        allowed_projects=slugs,
        lease_ttl=TTL,
        clock=clock,
    )


def test_t_b4_01_concurrent_claims_yield_exactly_one_winner(
    app_engine: Engine, tmp_path: Path, source_repo: Path
) -> None:
    project = _project_with_request(app_engine)
    clock = Clock()
    queues = [_queue(app_engine, tmp_path / "work", source_repo, frozenset({project["slug"]}), clock) for _ in range(2)]
    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def attempt(queue: RequestQueue, holder: str) -> None:
        barrier.wait()
        try:
            queue.claim(project["code"], holder)
            result = "won"
        except LeaseError:
            result = "refused"
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=attempt, args=(q, f"agent-{i}")) for i, q in enumerate(queues)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert sorted(outcomes) == ["refused", "won"]
    with app_engine.connect() as conn:
        active = conn.execute(
            text("SELECT count(*) FROM leases WHERE request_id = :r AND released_at IS NULL"),
            {"r": project["request_id"]},
        ).scalar_one()
        attempts = conn.execute(
            text("SELECT count(*) FROM job_attempts WHERE request_id = :r"), {"r": project["request_id"]}
        ).scalar_one()
    assert active == 1
    assert attempts == 1


def test_t_b4_02_expired_lease_returns_request_to_pending_and_removes_clone(
    app_engine: Engine, tmp_path: Path, source_repo: Path
) -> None:
    project = _project_with_request(app_engine)
    clock = Clock()
    queue = _queue(app_engine, tmp_path / "work", source_repo, frozenset({project["slug"]}), clock)
    queue.claim(project["code"], "agent-expiry")
    workspace = tmp_path / "work" / project["code"]
    assert workspace.exists()

    clock.now = clock.now + TTL + timedelta(minutes=1)
    pending = [record.id for record in queue.list_pending()]

    assert project["code"] in pending
    assert not workspace.exists()
    with app_engine.connect() as conn:
        lease = conn.execute(select(leases.c.release_reason).where(leases.c.request_id == project["request_id"])).all()
        attempt = conn.execute(
            select(job_attempts.c.status, job_attempts.c.end_reason).where(
                job_attempts.c.request_id == project["request_id"]
            )
        ).one()
        job_status = conn.execute(select(jobs.c.status).where(jobs.c.request_id == project["request_id"])).scalar_one()
        expired_event = conn.execute(
            text("SELECT count(*) FROM platform_events WHERE request_id = :r AND event_type = 'lease.expired'"),
            {"r": project["request_id"]},
        ).scalar_one()
    assert [row.release_reason for row in lease] == ["expired"]
    assert (attempt.status, attempt.end_reason) == ("expired", "expired")
    assert job_status == "queued"
    assert expired_event == 1


def test_t_b4_03_release_as_failed_closes_job_and_keeps_history(
    app_engine: Engine, tmp_path: Path, source_repo: Path
) -> None:
    project = _project_with_request(app_engine)
    clock = Clock()
    queue = _queue(app_engine, tmp_path / "work", source_repo, frozenset({project["slug"]}), clock)
    _, token = queue.claim(project["code"], "agent-fail")
    queue.update_status(project["code"], token, RequestState.FAILED)

    with app_engine.connect() as conn:
        job = conn.execute(
            select(jobs.c.status, jobs.c.finished_at).where(jobs.c.request_id == project["request_id"])
        ).one()
        attempt_status = conn.execute(
            select(job_attempts.c.status).where(job_attempts.c.request_id == project["request_id"])
        ).scalar_one()
        history = conn.execute(
            select(request_events.c.from_state, request_events.c.to_state)
            .where(request_events.c.request_id == project["request_id"])
            .order_by(request_events.c.id)
        ).all()
    assert job.status == "failed" and job.finished_at is not None
    assert attempt_status == "released"
    assert [(row.from_state, row.to_state) for row in history] == [
        (None, "Pending"),
        ("Pending", "Claimed"),
        ("Claimed", "Failed"),
    ]


def test_t_b4_04_submitted_diff_becomes_a_code_revision(app_engine: Engine, tmp_path: Path, source_repo: Path) -> None:
    project = _project_with_request(app_engine)
    clock = Clock()
    queue = _queue(app_engine, tmp_path / "work", source_repo, frozenset({project["slug"]}), clock)
    _, token = queue.claim(project["code"], "agent-diff")
    edited = tmp_path / "work" / project["code"] / STACK_FILE
    edited.write_text(BASE_TF + '\nresource "aws_security_group_rule" "x" {}\n', encoding="utf-8")

    submitted = queue.submit_code_diff(project["code"], token)

    assert submitted.state == RequestState.CODE_READY
    assert STACK_FILE in submitted.changed_files
    with app_engine.connect() as conn:
        revision = conn.execute(
            select(code_revisions.c.sequence, code_revisions.c.diff_sha256, code_revisions.c.changed_files).where(
                code_revisions.c.request_id == project["request_id"]
            )
        ).one()
    assert revision.sequence == 1
    assert len(revision.diff_sha256) == 64
    assert STACK_FILE in revision.changed_files


def test_t_b4_05_state_survives_a_restart(app_engine: Engine, tmp_path: Path, source_repo: Path) -> None:
    project = _project_with_request(app_engine)
    clock = Clock()
    first = _queue(app_engine, tmp_path / "work", source_repo, frozenset({project["slug"]}), clock)
    _, token = first.claim(project["code"], "agent-restart")

    # A brand-new store and queue (as after an API restart) reads the same claim and accepts the token.
    second = _queue(app_engine, tmp_path / "work", source_repo, frozenset({project["slug"]}), clock)
    record = second.get_configuration(project["code"], token)
    assert record.state == RequestState.CLAIMED
    assert record.lease is not None and record.lease.holder == "agent-restart"
    assert record.configuration["cidr_block"] == "10.10.3.0/24"


def test_t_b6_04_background_sweep_recovers_expired_claims_after_restart(
    app_engine: Engine, tmp_path: Path, source_repo: Path
) -> None:
    project = _project_with_request(app_engine)
    clock = Clock()
    queue = _queue(app_engine, tmp_path / "work", source_repo, frozenset({project["slug"]}), clock)
    queue.claim(project["code"], "agent-sweep")
    workspace = tmp_path / "work" / project["code"]
    assert workspace.exists()

    # The API restarts while the agent is gone. Nobody calls the agent; the lease simply runs out.
    clock.now = clock.now + TTL + timedelta(minutes=1)
    restarted = _queue(app_engine, tmp_path / "work", source_repo, frozenset({project["slug"]}), clock)
    result = restarted.sweep_all()

    # The sweep covers every project in the database, so other tests' claims may count too. The check is on our
    # request and on the next pass finding nothing left.
    assert result["recovered"] >= 1
    assert restarted.sweep_all()["recovered"] == 0
    assert not workspace.exists()
    assert PostgresRequestStore(app_engine).get(project["code"]).state == RequestState.PENDING


def test_t_b4_06_requests_outside_scope_are_invisible(app_engine: Engine, tmp_path: Path, source_repo: Path) -> None:
    project = _project_with_request(app_engine)
    clock = Clock()
    other_scope = _queue(app_engine, tmp_path / "work", source_repo, frozenset({f"proj-other-{uid()}"}), clock)
    assert project["code"] not in [record.id for record in other_scope.list_pending()]
    with pytest.raises(ScopeError):
        other_scope.claim(project["code"], "agent-outside")
