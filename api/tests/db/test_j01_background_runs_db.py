"""T-J01 background run lifecycle on real disposable PostgreSQL 16, runtime role sbe_app. Simulated work only.

Each case counts the work calls, so a duplicate run would fail it. The work never leaves the test process.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine, select, update

from app.auth.identity import Identity
from app.db.schema import job_attempts, jobs, requests
from app.services.background_executor import offer_queued_job
from app.services.background_runs import (
    PostgresBackgroundExecutor,
    cancel_queued_job,
    job_view,
    queue_background_job,
    recover_interrupted,
    utc_now,
)
from app.services.executor_bounded import TransientFailure
from app.services.requests_db import create_request, dashboard_actor
from tests.db.stage_b_support import GOOD_CONFIG, make_project, make_target, make_user


@pytest.fixture(autouse=True)
def _local_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")


class Calls:
    """Counts work calls. behaviour(n) decides what call n does."""

    def __init__(self, behaviour=None) -> None:  # type: ignore[no-untyped-def]
        self.count = 0
        self._behaviour = behaviour

    def __call__(self, job_id: str) -> str:
        self.count += 1
        if self._behaviour is not None:
            return self._behaviour(self.count)
        return "ok"


def _request(engine: Engine) -> tuple[dict, uuid.UUID]:
    project = make_project(engine)
    target = make_target(engine, project)
    user = make_user(engine, project, "requester")
    with engine.begin() as conn:
        _, code, _ = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(Identity(user_id=user["id"], login=user["login"])),
            idempotency_key=f"j01-{user['login']}",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="J01 background run",
            configuration=dict(GOOD_CONFIG),
        )
        request_id = conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()
    return project, request_id


def _executor(engine: Engine, work: Calls, max_attempts: int = 3) -> PostgresBackgroundExecutor:
    return PostgresBackgroundExecutor(
        engine, app_env="local", features=frozenset({"background_runs"}), work=work, max_attempts=max_attempts
    )


def _offer(engine: Engine, project: dict, request_id: uuid.UUID, executor: PostgresBackgroundExecutor):  # type: ignore[no-untyped-def]
    with engine.begin() as conn:
        return offer_queued_job(conn, project["id"], request_id, executor)


def _attempts(engine: Engine, request_id: uuid.UUID) -> list[tuple[int, str, str | None]]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(job_attempts.c.attempt_no, job_attempts.c.status, job_attempts.c.end_reason)
            .where(job_attempts.c.request_id == request_id)
            .order_by(job_attempts.c.attempt_no)
        ).all()
    return [(row.attempt_no, row.status, row.end_reason) for row in rows]


def _job_status(engine: Engine, request_id: uuid.UUID) -> tuple[str, bool]:
    with engine.connect() as conn:
        row = conn.execute(select(jobs.c.status, jobs.c.finished_at).where(jobs.c.request_id == request_id)).one()
    return row.status, row.finished_at is not None


def test_t_j01_db_01_queued_job_runs_once_and_is_recorded(app_engine: Engine) -> None:
    project, request_id = _request(app_engine)
    queue_background_job(app_engine, project["id"], request_id)
    work = Calls()
    outcome = _offer(app_engine, project, request_id, _executor(app_engine, work))
    assert outcome is not None and outcome.started is True and outcome.reason == ""
    assert work.count == 1
    assert _job_status(app_engine, request_id) == ("succeeded", True)
    assert _attempts(app_engine, request_id) == [(1, "succeeded", "")]


def test_t_j01_db_02_a_transient_failure_is_retried_as_a_new_attempt(app_engine: Engine) -> None:
    project, request_id = _request(app_engine)
    queue_background_job(app_engine, project["id"], request_id)

    def first_fails(n: int) -> str:
        if n == 1:
            raise TransientFailure
        return "ok"

    work = Calls(first_fails)
    _offer(app_engine, project, request_id, _executor(app_engine, work))
    assert work.count == 2
    assert _attempts(app_engine, request_id) == [(1, "failed", "transient"), (2, "succeeded", "")]
    assert _job_status(app_engine, request_id) == ("succeeded", True)


def test_t_j01_db_03_retries_stop_at_the_limit_and_the_job_fails(app_engine: Engine) -> None:
    project, request_id = _request(app_engine)
    queue_background_job(app_engine, project["id"], request_id)

    def always_transient(n: int) -> str:
        raise TransientFailure

    work = Calls(always_transient)
    outcome = _offer(app_engine, project, request_id, _executor(app_engine, work, max_attempts=2))
    assert outcome is not None and outcome.reason == "retries_exhausted"
    assert work.count == 2
    assert _attempts(app_engine, request_id) == [
        (1, "failed", "transient"),
        (2, "failed", "retries_exhausted"),
    ]
    assert _job_status(app_engine, request_id) == ("failed", True)


def test_t_j01_db_04_a_work_error_is_terminal_and_its_text_is_not_stored(app_engine: Engine) -> None:
    project, request_id = _request(app_engine)
    queue_background_job(app_engine, project["id"], request_id)

    def boom(n: int) -> str:
        raise RuntimeError("secret detail that must not be stored")

    work = Calls(boom)
    outcome = _offer(app_engine, project, request_id, _executor(app_engine, work))
    assert outcome is not None and outcome.reason == "work_error"
    assert work.count == 1
    assert _attempts(app_engine, request_id) == [(1, "failed", "work_error")]
    view = job_view(app_engine, project["id"], request_id)
    assert view is not None and "secret" not in str(view)


def test_t_j01_db_05_a_finished_job_is_not_offered_again(app_engine: Engine) -> None:
    project, request_id = _request(app_engine)
    queue_background_job(app_engine, project["id"], request_id)
    work = Calls()
    _offer(app_engine, project, request_id, _executor(app_engine, work))
    assert _offer(app_engine, project, request_id, _executor(app_engine, work)) is None
    assert work.count == 1
    assert _attempts(app_engine, request_id) == [(1, "succeeded", "")]


def test_t_j01_db_06_a_second_open_job_for_the_request_is_refused(app_engine: Engine) -> None:
    project, request_id = _request(app_engine)
    queue_background_job(app_engine, project["id"], request_id)
    with pytest.raises(ValueError, match="already has an open job"):
        queue_background_job(app_engine, project["id"], request_id)


def test_t_j01_db_07_a_queued_job_can_be_cancelled_and_then_is_not_run(app_engine: Engine) -> None:
    project, request_id = _request(app_engine)
    queue_background_job(app_engine, project["id"], request_id)
    assert cancel_queued_job(app_engine, project["id"], request_id, utc_now()) is True
    assert _job_status(app_engine, request_id) == ("cancelled", True)
    work = Calls()
    assert _offer(app_engine, project, request_id, _executor(app_engine, work)) is None
    assert work.count == 0


def test_t_j01_db_08_a_restart_mid_run_fails_the_job_and_never_repeats_the_work(app_engine: Engine) -> None:
    project, request_id = _request(app_engine)
    queue_background_job(app_engine, project["id"], request_id)

    def restart_during_work(n: int) -> str:
        # The process "dies" while the work runs: the startup pass sees the running job first.
        assert recover_interrupted(app_engine, utc_now()) == 1
        return "ok"

    work = Calls(restart_during_work)
    _offer(app_engine, project, request_id, _executor(app_engine, work))
    assert work.count == 1
    assert _job_status(app_engine, request_id) == ("failed", True)
    assert _attempts(app_engine, request_id) == [(1, "failed", "restart")]
    assert recover_interrupted(app_engine, utc_now()) == 0


def test_t_j01_db_09_the_queued_manual_job_is_converted_and_no_second_job_is_added(app_engine: Engine) -> None:
    """Every request is created with one queued manual_ide job. A background run converts that job (same id, background
    mode) instead of adding a second open job, which the unique index would refuse anyway."""
    project, request_id = _request(app_engine)
    with app_engine.connect() as conn:
        manual = conn.execute(select(jobs.c.id, jobs.c.execution_mode).where(jobs.c.request_id == request_id)).one()
    assert manual.execution_mode == "manual_ide"

    converted_id = queue_background_job(app_engine, project["id"], request_id)

    assert converted_id == manual.id
    with app_engine.connect() as conn:
        rows = conn.execute(
            select(jobs.c.id, jobs.c.execution_mode, jobs.c.status).where(jobs.c.request_id == request_id)
        ).all()
    assert [(row.id, row.execution_mode, row.status) for row in rows] == [(manual.id, "background_agent", "queued")]


def test_t_j01_db_10_a_running_manual_job_is_refused_and_left_unchanged(app_engine: Engine) -> None:
    project, request_id = _request(app_engine)
    with app_engine.begin() as conn:
        conn.execute(update(jobs).where(jobs.c.request_id == request_id).values(status="running"))

    with pytest.raises(ValueError, match="already has an open job"):
        queue_background_job(app_engine, project["id"], request_id)

    with app_engine.connect() as conn:
        row = conn.execute(select(jobs.c.execution_mode, jobs.c.status).where(jobs.c.request_id == request_id)).one()
    assert (row.execution_mode, row.status) == ("manual_ide", "running")
