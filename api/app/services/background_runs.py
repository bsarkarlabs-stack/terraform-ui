"""J01: background run lifecycle persisted in PostgreSQL. Simulated work only.

Tables used (existing schema, no migration):
- jobs: queued -> running -> succeeded | failed | cancelled, with finished_at for the end states.
- job_attempts: one row per attempt (attempt_no, lease_epoch = attempt_no, status running -> succeeded | failed,
  ended_at and end_reason). agent_session_id stays null: a background run has no agent session.
- request_events: the refusal reason when a queued job is not started (written by offer_queued_job).

Rules:
- Gates: the `background_runs` flag (route and executor) and APP_ENV local or test (executor). A closed gate raises
  ExecutorDisabled, the same exception as the test-only executor in executor_bounded.py.
- Claim: queued -> running is one compare-and-set UPDATE. Only one caller wins; a losing caller starts nothing.
- Bounds: at most max_attempts attempts (1 to ATTEMPTS_CEILING). Only TransientFailure is retried. Any other error is
  terminal, and its text is never stored (end_reason is a fixed code).
- Restart: recover_interrupted() marks every job still `running` as failed with end_reason "restart". It never runs the
  work again without a new start.
- Work: the caller passes the work function. The default does nothing outside the platform: no Cursor, model, shell,
  Terraform, AWS or GitHub.

Not in this slice: cancel of a running job (only queued jobs can be cancelled), storing a result text (no column),
and a request state change when the job ends.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, insert, select, update

from app.db.schema import job_attempts, jobs, requests
from app.services.background_executor import BACKGROUND_MODE, BackgroundExecutor, StartOutcome
from app.services.executor_bounded import (
    ALLOWED_ENVIRONMENTS,
    ATTEMPTS_CEILING,
    FLAG,
    ExecutorDisabled,
    TransientFailure,
)

RUN_NOT_QUEUED = "not_queued"
RUN_NO_REQUEST = "no_request"
END_TRANSIENT = "transient"
END_RETRIES = "retries_exhausted"
END_WORK_ERROR = "work_error"
END_RESTART = "restart"

WorkFunction = Callable[[str], str]


def utc_now() -> datetime:
    return datetime.now(UTC)


def simulated_work(job_id: str) -> str:
    """The default work: it does nothing outside the platform and returns a fixed text."""
    return "simulated background run (no external work)"


# The execution mode a request's own queued job gets when it is created (requests_db.py). See queue_background_job.
MANUAL_MODE = "manual_ide"


def _latest_job(conn: Any, project_id: uuid.UUID, request_id: uuid.UUID) -> Any:
    return conn.execute(
        select(jobs.c.id, jobs.c.status, jobs.c.finished_at, jobs.c.created_at)
        .where(
            jobs.c.project_id == project_id,
            jobs.c.request_id == request_id,
            jobs.c.execution_mode == BACKGROUND_MODE,
        )
        .order_by(jobs.c.created_at.desc(), jobs.c.id)
        .limit(1)
    ).first()


def queue_background_job(engine: Engine, project_id: uuid.UUID, request_id: uuid.UUID) -> uuid.UUID:
    """Queue one background job for a Pending request of this project. Refuses a second open job for the request."""
    with engine.begin() as conn:
        state = conn.execute(
            select(requests.c.state).where(requests.c.project_id == project_id, requests.c.id == request_id)
        ).scalar_one_or_none()
        if state is None:
            raise LookupError("request not found")
        if state != "Pending":
            raise ValueError("only a Pending request can be queued for background execution")
        open_job = conn.execute(
            select(jobs.c.id, jobs.c.status, jobs.c.execution_mode).where(
                jobs.c.request_id == request_id,
                jobs.c.status.in_(("queued", "running")),
            )
        ).first()
        if open_job is not None:
            # A request gets a queued manual_ide job when it is created. That job is converted to the background mode
            # (one open job per request, kept by the unique index). A running job, or a job already in background mode,
            # is refused. Nothing is inserted for it.
            if open_job.status == "queued" and open_job.execution_mode == MANUAL_MODE:
                converted = conn.execute(
                    update(jobs)
                    .where(
                        jobs.c.id == open_job.id,
                        jobs.c.status == "queued",
                        jobs.c.execution_mode == MANUAL_MODE,
                    )
                    .values(execution_mode=BACKGROUND_MODE)
                    .returning(jobs.c.id)
                ).first()
                if converted is not None:
                    return converted.id
            raise ValueError("this request already has an open job")
        return conn.execute(
            insert(jobs)
            .values(
                project_id=project_id,
                request_id=request_id,
                kind="code_change",
                execution_mode=BACKGROUND_MODE,
                status="queued",
            )
            .returning(jobs.c.id)
        ).scalar_one()


def cancel_queued_job(engine: Engine, project_id: uuid.UUID, request_id: uuid.UUID, now: datetime) -> bool:
    """Cancel the queued background job of a request. A running job is not cancelled here. Returns True when one was."""
    with engine.begin() as conn:
        row = conn.execute(
            update(jobs)
            .where(
                jobs.c.project_id == project_id,
                jobs.c.request_id == request_id,
                jobs.c.execution_mode == BACKGROUND_MODE,
                jobs.c.status == "queued",
            )
            .values(status="cancelled", finished_at=now)
            .returning(jobs.c.id)
        ).first()
    return row is not None


def job_view(engine: Engine, project_id: uuid.UUID, request_id: uuid.UUID) -> dict[str, Any] | None:
    """The latest background job of the request and its attempts. Read only."""
    with engine.connect() as conn:
        job = _latest_job(conn, project_id, request_id)
        if job is None:
            return None
        attempts = conn.execute(
            select(
                job_attempts.c.attempt_no,
                job_attempts.c.status,
                job_attempts.c.end_reason,
                job_attempts.c.started_at,
                job_attempts.c.ended_at,
            )
            .where(job_attempts.c.job_id == job.id, job_attempts.c.project_id == project_id)
            .order_by(job_attempts.c.attempt_no)
        ).all()
    return {
        "job_id": str(job.id),
        "status": job.status,
        "finished_at": None if job.finished_at is None else job.finished_at.isoformat(),
        "attempts": [
            {
                "attempt_no": row.attempt_no,
                "status": row.status,
                "end_reason": row.end_reason,
                "started_at": row.started_at.isoformat(),
                "ended_at": None if row.ended_at is None else row.ended_at.isoformat(),
            }
            for row in attempts
        ],
    }


def recover_interrupted(engine: Engine, now: datetime) -> int:
    """Startup pass. Every background job still `running` belongs to an earlier process: fail it, never re-run it.
    Returns how many jobs were ended. A second pass changes nothing."""
    ended = 0
    with engine.begin() as conn:
        stuck = conn.execute(
            select(jobs.c.id, jobs.c.project_id)
            .where(jobs.c.status == "running", jobs.c.execution_mode == BACKGROUND_MODE)
            .with_for_update()
        ).all()
        for row in stuck:
            conn.execute(
                update(job_attempts)
                .where(job_attempts.c.job_id == row.id, job_attempts.c.status == "running")
                .values(status="failed", ended_at=now, end_reason=END_RESTART)
            )
            conn.execute(
                update(jobs)
                .where(jobs.c.id == row.id, jobs.c.status == "running")
                .values(status="failed", finished_at=now)
            )
            ended += 1
    return ended


class PostgresBackgroundExecutor(BackgroundExecutor):
    """Starts the queued background job of one request and records every step in PostgreSQL."""

    def __init__(
        self,
        engine: Engine,
        *,
        app_env: str,
        features: frozenset[str],
        work: WorkFunction = simulated_work,
        max_attempts: int = 3,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        if app_env not in ALLOWED_ENVIRONMENTS or FLAG not in features:
            raise ExecutorDisabled("background execution is disabled: the test-only gate is closed")
        if not 1 <= max_attempts <= ATTEMPTS_CEILING:
            raise ValueError(f"max_attempts must be 1..{ATTEMPTS_CEILING}")
        self._engine = engine
        self._work = work
        self._max_attempts = max_attempts
        self._clock = clock

    def start(self, request_id: uuid.UUID) -> StartOutcome:
        claimed = self._claim(request_id)
        if isinstance(claimed, StartOutcome):
            return claimed
        job_id, project_id = claimed
        for attempt_no in range(1, self._max_attempts + 1):
            self._open_attempt(job_id, project_id, request_id, attempt_no)
            try:
                self._work(str(job_id))
            except TransientFailure:
                if attempt_no < self._max_attempts:
                    self._end_attempt(job_id, attempt_no, "failed", END_TRANSIENT)
                    continue  # the retry is a new attempt row, with its own epoch
                self._end_attempt(job_id, attempt_no, "failed", END_RETRIES)
                self._end_job(job_id, "failed")
                return StartOutcome(started=True, reason=END_RETRIES)
            except Exception:  # a work error is terminal; its text is never stored
                self._end_attempt(job_id, attempt_no, "failed", END_WORK_ERROR)
                self._end_job(job_id, "failed")
                return StartOutcome(started=True, reason=END_WORK_ERROR)
            self._end_attempt(job_id, attempt_no, "succeeded", "")
            self._end_job(job_id, "succeeded")
            return StartOutcome(started=True, reason="")
        return StartOutcome(started=True, reason=END_RETRIES)  # not reached: the loop always returns

    def _claim(self, request_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID] | StartOutcome:
        with self._engine.begin() as conn:
            project_id = conn.execute(
                select(requests.c.project_id).where(requests.c.id == request_id)
            ).scalar_one_or_none()
            if project_id is None:
                return StartOutcome(started=False, reason=RUN_NO_REQUEST)
            row = conn.execute(
                update(jobs)
                .where(
                    jobs.c.request_id == request_id,
                    jobs.c.execution_mode == BACKGROUND_MODE,
                    jobs.c.status == "queued",
                )
                .values(status="running")
                .returning(jobs.c.id)
            ).first()
        if row is None:
            return StartOutcome(started=False, reason=RUN_NOT_QUEUED)
        return row.id, project_id

    def _open_attempt(self, job_id: uuid.UUID, project_id: uuid.UUID, request_id: uuid.UUID, attempt_no: int) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                insert(job_attempts).values(
                    project_id=project_id,
                    job_id=job_id,
                    request_id=request_id,
                    attempt_no=attempt_no,
                    lease_epoch=attempt_no,
                    status="running",
                    agent_session_id=None,
                    started_at=self._clock(),
                )
            )

    def _end_attempt(self, job_id: uuid.UUID, attempt_no: int, status: str, reason: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                update(job_attempts)
                .where(
                    job_attempts.c.job_id == job_id,
                    job_attempts.c.attempt_no == attempt_no,
                    job_attempts.c.status == "running",
                )
                .values(status=status, ended_at=self._clock(), end_reason=reason)
            )

    def _end_job(self, job_id: uuid.UUID, status: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                update(jobs)
                .where(jobs.c.id == job_id, jobs.c.status == "running")
                .values(status=status, finished_at=self._clock())
            )
