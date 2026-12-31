"""Test-only background executor with bounded retries, limits and cancellation (J01).

Simulated work only. Nothing here starts Cursor, a model, a shell, Terraform, AWS or GitHub. A caller supplies the work
function, and tests supply a fake one.

Gates (real unattended execution stays disabled):
- The executor refuses to start unless the `background_runs` flag is on AND APP_ENV is `local` or `test`.
- Only jobs in execution mode `background_agent` are accepted. A manual IDE job is never run here.

Bounds:
- At most `max_attempts` attempts per job. Only TransientFailure is retried, with a finite backoff schedule.
- Each attempt has a wall-clock deadline, checked at each checkpoint the work calls. A timeout is terminal.
- At most `max_concurrent` running jobs and `max_jobs` jobs in the store.

Cancellation and restart:
- cancel() on a queued or interrupted job ends it at once. On a running job, the next checkpoint or the completion
  ends it, and the result is discarded. Cancel wins over a completion that has not been recorded yet.
- A job is completed at most once. A duplicate run() of a succeeded job returns the stored result and runs no work.
- Starting an executor on a store that holds a `running` job marks that job `interrupted`. The old attempt's token no
  longer matches, so a late completion from it is refused. Nothing is re-run without a new run() call.

Refusals and failures store a fixed reason code, never the exception text or the work output beyond RESULT_LIMIT.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace

from app.services.background_executor import BACKGROUND_MODE, BackgroundExecutor, StartOutcome

FLAG = "background_runs"
ALLOWED_ENVIRONMENTS = frozenset({"local", "test"})
RESULT_LIMIT = 200
QUEUED, RUNNING, SUCCEEDED, FAILED, CANCELLED, INTERRUPTED = (
    "queued",
    "running",
    "succeeded",
    "failed",
    "cancelled",
    "interrupted",
)
TERMINAL = frozenset({SUCCEEDED, FAILED, CANCELLED})
# Upper limits, so a typing mistake cannot create an unbounded loop or a large store.
ATTEMPTS_CEILING, CONCURRENT_CEILING, JOBS_CEILING, SECONDS_CEILING = 5, 8, 1000, 300.0


class ExecutorDisabled(RuntimeError):
    """The gate is closed: the flag is off, or the environment is not local or test."""


class TransientFailure(Exception):
    """Raised by work for a failure that a retry may fix. The only error that is retried."""


class Cancelled(Exception):
    """Raised at a checkpoint when cancellation was requested."""


class AttemptTimedOut(Exception):
    """Raised at a checkpoint when the attempt passed its deadline."""


@dataclass(frozen=True)
class Limits:
    max_attempts: int = 3
    max_concurrent: int = 1
    max_jobs: int = 100
    attempt_seconds: float = 30.0
    backoff_seconds: tuple[float, ...] = (1.0, 2.0)

    def __post_init__(self) -> None:
        if not 1 <= self.max_attempts <= ATTEMPTS_CEILING:
            raise ValueError(f"max_attempts must be 1..{ATTEMPTS_CEILING}")
        if not 1 <= self.max_concurrent <= CONCURRENT_CEILING:
            raise ValueError(f"max_concurrent must be 1..{CONCURRENT_CEILING}")
        if not 1 <= self.max_jobs <= JOBS_CEILING:
            raise ValueError(f"max_jobs must be 1..{JOBS_CEILING}")
        if not 0 < self.attempt_seconds <= SECONDS_CEILING:
            raise ValueError(f"attempt_seconds must be above 0 and at most {SECONDS_CEILING}")
        if any(not 0 <= delay <= SECONDS_CEILING for delay in self.backoff_seconds):
            raise ValueError("each backoff delay must be 0..300 seconds")


@dataclass(frozen=True)
class JobRecord:
    job_id: str
    status: str = QUEUED
    attempts: int = 0
    attempt_token: str | None = None
    cancel_requested: bool = False
    result: str | None = None
    reason: str = ""


@dataclass(frozen=True)
class RunOutcome:
    record: JobRecord
    started: bool
    reason: str


class Attempt:
    """What the work sees. Work calls checkpoint() at each step it can safely stop at."""

    def __init__(self, number: int, deadline: float, clock: Callable[[], float], cancelled: Callable[[], bool]) -> None:
        self.number = number
        self._deadline = deadline
        self._clock = clock
        self._cancelled = cancelled

    def checkpoint(self) -> None:
        if self._cancelled():
            raise Cancelled
        if self._clock() >= self._deadline:
            raise AttemptTimedOut


WorkFunction = Callable[[str, Attempt], str]


class JobStore:
    """In-memory job records. Two executors that share one store model a restart of the same process."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self._jobs: dict[str, JobRecord] = {}

    def get(self, job_id: str) -> JobRecord | None:
        return self._jobs.get(job_id)

    def put(self, record: JobRecord) -> None:
        self._jobs[record.job_id] = record

    def all(self) -> list[JobRecord]:
        return list(self._jobs.values())

    def count(self) -> int:
        return len(self._jobs)


class BoundedExecutor(BackgroundExecutor):
    def __init__(
        self,
        *,
        app_env: str,
        features: frozenset[str],
        store: JobStore,
        work: WorkFunction,
        limits: Limits | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if app_env not in ALLOWED_ENVIRONMENTS or FLAG not in features:
            raise ExecutorDisabled("background execution is disabled: the test-only gate is closed")
        self._store = store
        self._work = work
        self._limits = limits or Limits()
        self._clock = clock
        self._sleep = sleep
        self.recover()

    # --- restart -------------------------------------------------------------------------------------
    def recover(self) -> list[str]:
        """Mark every job that was running in an earlier process as interrupted. Returns their ids."""
        interrupted: list[str] = []
        with self._store.lock:
            for record in self._store.all():
                if record.status == RUNNING:
                    self._store.put(replace(record, status=INTERRUPTED, attempt_token=None, reason="restart"))
                    interrupted.append(record.job_id)
        return interrupted

    # --- public API ----------------------------------------------------------------------------------
    def start(self, request_id: uuid.UUID) -> StartOutcome:
        outcome = self.run(str(request_id), BACKGROUND_MODE)
        return StartOutcome(started=outcome.started, reason=outcome.reason)

    def run(self, job_id: str, execution_mode: str) -> RunOutcome:
        if execution_mode != BACKGROUND_MODE:
            return RunOutcome(JobRecord(job_id), False, "manual_mode_not_offered")
        admitted = self._admit(job_id)
        if isinstance(admitted, RunOutcome):
            return admitted
        return self._execute(job_id, admitted)

    def cancel(self, job_id: str) -> bool:
        with self._store.lock:
            record = self._store.get(job_id)
            if record is None or record.status in TERMINAL:
                return False
            if record.status in (QUEUED, INTERRUPTED):
                self._store.put(replace(record, status=CANCELLED, cancel_requested=True, reason="cancelled"))
            else:
                self._store.put(replace(record, cancel_requested=True))
            return True

    def record(self, job_id: str) -> JobRecord | None:
        return self._store.get(job_id)

    # --- internals -----------------------------------------------------------------------------------
    def _admit(self, job_id: str) -> JobRecord | RunOutcome:
        """Check the bounds and mark the job running. Returns the record to execute, or the refusal outcome."""
        with self._store.lock:
            record = self._store.get(job_id)
            if record is None:
                if self._store.count() >= self._limits.max_jobs:
                    return RunOutcome(JobRecord(job_id), False, "job_limit")
                record = JobRecord(job_id)
            if record.status == SUCCEEDED:
                return RunOutcome(record, False, "already_succeeded")  # idempotent: no work runs again
            if record.status in TERMINAL:
                return RunOutcome(record, False, record.status)
            if record.status == RUNNING:
                return RunOutcome(record, False, "already_running")
            if record.attempts >= self._limits.max_attempts:
                failed = replace(record, status=FAILED, reason="attempts_exhausted")
                self._store.put(failed)
                return RunOutcome(failed, False, "attempts_exhausted")
            running = sum(1 for other in self._store.all() if other.status == RUNNING)
            if running >= self._limits.max_concurrent:
                return RunOutcome(record, False, "concurrency_limit")
            admitted = replace(record, status=RUNNING, reason="")
            self._store.put(admitted)
            return admitted

    def _execute(self, job_id: str, record: JobRecord) -> RunOutcome:
        while True:
            token = uuid.uuid4().hex
            with self._store.lock:
                current = self._store.get(job_id)
                if current is None or current.status != RUNNING:
                    return RunOutcome(current or record, False, "not_running")
                if current.cancel_requested:  # cancelled between attempts: no new attempt starts
                    cancelled = replace(current, status=CANCELLED, attempt_token=None, reason="cancelled")
                    self._store.put(cancelled)
                    return RunOutcome(cancelled, True, "cancelled")
                attempt_number = current.attempts + 1
                self._store.put(replace(current, attempts=attempt_number, attempt_token=token))
            attempt = Attempt(
                attempt_number,
                self._clock() + self._limits.attempt_seconds,
                self._clock,
                lambda: self._cancel_requested(job_id),
            )
            try:
                result = self._work(job_id, attempt)
            except TransientFailure:
                if attempt_number >= self._limits.max_attempts:
                    return self._finish(job_id, token, FAILED, "retries_exhausted", None, started=True)
                self._sleep(self._backoff(attempt_number))
                continue  # the loop re-checks cancellation and the stale-attempt token before any new attempt
            except Cancelled:
                return self._finish(job_id, token, CANCELLED, "cancelled", None, started=True)
            except AttemptTimedOut:
                return self._finish(job_id, token, FAILED, "timeout", None, started=True)
            except Exception:  # a work error is terminal; its text is never stored
                return self._finish(job_id, token, FAILED, "work_error", None, started=True)
            if self._cancel_requested(job_id):
                return self._finish(job_id, token, CANCELLED, "cancelled", None, started=True)
            return self._finish(job_id, token, SUCCEEDED, "", result, started=True)

    def _backoff(self, attempt_number: int) -> float:
        schedule = self._limits.backoff_seconds
        return schedule[min(attempt_number - 1, len(schedule) - 1)] if schedule else 0.0

    def _cancel_requested(self, job_id: str) -> bool:
        record = self._store.get(job_id)
        return record is not None and record.cancel_requested

    def _finish(
        self, job_id: str, token: str, status: str, reason: str, result: str | None, *, started: bool
    ) -> RunOutcome:
        """Record the end of one attempt. A stale attempt (token no longer current) records nothing."""
        with self._store.lock:
            record = self._store.get(job_id)
            if record is None or record.attempt_token != token:
                return RunOutcome(record or JobRecord(job_id), started, "stale_attempt")
            final = replace(
                record,
                status=status,
                reason=reason,
                attempt_token=None,
                result=None if result is None else result[:RESULT_LIMIT],
            )
            self._store.put(final)
            return RunOutcome(final, started, reason or status)
