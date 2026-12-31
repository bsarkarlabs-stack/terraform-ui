"""T-J01 (test-only background executor, simulated): bounded retries, limits, cancellation and restart.

Simulated work only. The clock and the sleep are fakes, so no test waits. Each case checks the work call count, so a
duplicate execution would fail it. Real unattended execution is refused by the gate in every case that asks for it.
"""

from __future__ import annotations

import uuid

import pytest

from app.services.background_executor import BACKGROUND_MODE
from app.services.executor_bounded import (
    CANCELLED,
    FAILED,
    INTERRUPTED,
    QUEUED,
    RUNNING,
    SUCCEEDED,
    Attempt,
    BoundedExecutor,
    ExecutorDisabled,
    JobRecord,
    JobStore,
    Limits,
    TransientFailure,
)

FLAGS = frozenset({"background_runs"})
JOB = "req-0401"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []
        self.on_sleep = None  # optional hook, run during a backoff sleep

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds
        if self.on_sleep is not None:
            self.on_sleep()


class Calls:
    def __init__(self, behaviour) -> None:  # type: ignore[no-untyped-def]
        self.count = 0
        self._behaviour = behaviour

    def __call__(self, job_id: str, attempt: Attempt) -> str:
        self.count += 1
        return self._behaviour(job_id, attempt, self.count)


def executor(work, *, store=None, limits=None, clock=None, app_env="test", flags=FLAGS):  # type: ignore[no-untyped-def]
    clock = clock or Clock()
    return BoundedExecutor(
        app_env=app_env,
        features=flags,
        store=store or JobStore(),
        work=work,
        limits=limits or Limits(),
        clock=clock,
        sleep=clock.sleep,
    )


def ok(job_id: str, attempt: Attempt, n: int) -> str:
    return "done"


def test_gate_is_closed_without_the_flag_or_outside_local_and_test() -> None:
    with pytest.raises(ExecutorDisabled):
        executor(Calls(ok), flags=frozenset())
    with pytest.raises(ExecutorDisabled):
        executor(Calls(ok), app_env="production")
    with pytest.raises(ExecutorDisabled):
        executor(Calls(ok), app_env="staging")


def test_one_success_runs_the_work_once_and_a_duplicate_run_returns_the_stored_result() -> None:
    work = Calls(ok)
    ex = executor(work)
    first = ex.run(JOB, BACKGROUND_MODE)
    again = ex.run(JOB, BACKGROUND_MODE)
    assert (first.record.status, first.record.result, first.record.attempts) == (SUCCEEDED, "done", 1)
    assert again.reason == "already_succeeded"
    assert work.count == 1


def test_transient_failures_retry_only_up_to_the_attempt_limit_with_the_backoff_schedule() -> None:
    clock = Clock()

    def always_transient(job_id: str, attempt: Attempt, n: int) -> str:
        raise TransientFailure

    work = Calls(always_transient)
    ex = executor(work, limits=Limits(max_attempts=3, backoff_seconds=(1.0, 2.0)), clock=clock)
    outcome = ex.run(JOB, BACKGROUND_MODE)
    assert work.count == 3
    assert clock.sleeps == [1.0, 2.0]  # no sleep after the last attempt
    assert (outcome.record.status, outcome.record.reason) == (FAILED, "retries_exhausted")


def test_a_transient_failure_that_clears_succeeds_within_the_limit() -> None:
    def fails_once(job_id: str, attempt: Attempt, n: int) -> str:
        if n == 1:
            raise TransientFailure
        return "after retry"

    work = Calls(fails_once)
    outcome = executor(work).run(JOB, BACKGROUND_MODE)
    assert (outcome.record.status, outcome.record.attempts, outcome.record.result) == (SUCCEEDED, 2, "after retry")
    assert work.count == 2


def test_other_errors_are_terminal_and_their_text_is_never_stored() -> None:
    def broken(job_id: str, attempt: Attempt, n: int) -> str:
        raise RuntimeError("secret-token-value")

    work = Calls(broken)
    outcome = executor(work).run(JOB, BACKGROUND_MODE)
    assert work.count == 1
    assert (outcome.record.status, outcome.record.reason) == (FAILED, "work_error")
    assert "secret-token-value" not in repr(outcome.record)


def test_an_attempt_past_its_deadline_is_stopped_at_the_checkpoint_and_not_retried() -> None:
    clock = Clock()

    def slow(job_id: str, attempt: Attempt, n: int) -> str:
        clock.now += 31.0  # limit is 30 seconds
        attempt.checkpoint()
        return "never stored"

    work = Calls(slow)
    outcome = executor(work, limits=Limits(attempt_seconds=30.0), clock=clock).run(JOB, BACKGROUND_MODE)
    assert work.count == 1
    assert (outcome.record.status, outcome.record.reason, outcome.record.result) == (FAILED, "timeout", None)


def test_cancel_during_work_stops_at_the_next_checkpoint_and_nothing_is_retried() -> None:
    holder: dict[str, BoundedExecutor] = {}

    def cancelling(job_id: str, attempt: Attempt, n: int) -> str:
        holder["ex"].cancel(job_id)
        attempt.checkpoint()  # raises Cancelled
        return "never stored"

    work = Calls(cancelling)
    ex = executor(work)
    holder["ex"] = ex
    outcome = ex.run(JOB, BACKGROUND_MODE)
    assert work.count == 1
    assert (outcome.record.status, outcome.record.result) == (CANCELLED, None)


def test_cancel_that_arrives_before_completion_wins_and_discards_the_result() -> None:
    holder: dict[str, BoundedExecutor] = {}

    def finishes_after_cancel(job_id: str, attempt: Attempt, n: int) -> str:
        holder["ex"].cancel(job_id)
        return "late result"

    ex = executor(Calls(finishes_after_cancel))
    holder["ex"] = ex
    outcome = ex.run(JOB, BACKGROUND_MODE)
    assert (outcome.record.status, outcome.record.result) == (CANCELLED, None)


def test_cancel_between_retries_starts_no_further_attempt() -> None:
    clock = Clock()
    holder: dict[str, BoundedExecutor] = {}

    def transient(job_id: str, attempt: Attempt, n: int) -> str:
        raise TransientFailure

    work = Calls(transient)
    ex = executor(work, clock=clock, limits=Limits(max_attempts=3))
    holder["ex"] = ex
    clock.on_sleep = lambda: holder["ex"].cancel(JOB)  # cancelled during the backoff
    outcome = ex.run(JOB, BACKGROUND_MODE)
    assert work.count == 1
    assert (outcome.record.status, outcome.record.reason) == (CANCELLED, "cancelled")


def test_a_queued_job_cancelled_before_run_never_runs() -> None:
    store = JobStore()
    store.put(JobRecord(JOB, QUEUED))
    work = Calls(ok)
    ex = executor(work, store=store)
    assert ex.cancel(JOB) is True
    outcome = ex.run(JOB, BACKGROUND_MODE)
    assert work.count == 0
    assert outcome.record.status == CANCELLED


def test_restart_during_work_marks_the_job_interrupted_and_the_late_result_is_refused() -> None:
    store = JobStore()
    holder: dict[str, object] = {}

    def restart_mid_work(job_id: str, attempt: Attempt, n: int) -> str:
        # A second process starts on the same store while this attempt is still running.
        holder["second"] = executor(Calls(ok), store=store)
        return "late result from the old process"

    old_work = Calls(restart_mid_work)
    old = executor(old_work, store=store)
    outcome = old.run(JOB, BACKGROUND_MODE)
    assert outcome.reason == "stale_attempt"
    record = store.get(JOB)
    assert record is not None and record.status == INTERRUPTED and record.result is None

    second = holder["second"]
    assert isinstance(second, BoundedExecutor)
    new_work = Calls(ok)
    second._work = new_work  # the restarted process runs the job once, with its own work
    rerun = second.run(JOB, BACKGROUND_MODE)
    assert (rerun.record.status, rerun.record.result) == (SUCCEEDED, "done")
    assert old_work.count == 1 and new_work.count == 1  # one result in total, no duplicate execution


def test_restart_does_not_rerun_an_interrupted_job_by_itself() -> None:
    store = JobStore()
    store.put(JobRecord(JOB, RUNNING, attempts=1))
    work = Calls(ok)
    ex = executor(work, store=store)
    assert ex.record(JOB).status == INTERRUPTED  # type: ignore[union-attr]
    assert work.count == 0


def test_concurrency_limit_refuses_a_second_job_and_leaves_it_unstarted() -> None:
    holder: dict[str, BoundedExecutor] = {}
    second_outcome: list[str] = []

    def first(job_id: str, attempt: Attempt, n: int) -> str:
        second_outcome.append(holder["ex"].run("req-0402", BACKGROUND_MODE).reason)
        return "first"

    work = Calls(first)
    ex = executor(work, limits=Limits(max_concurrent=1))
    holder["ex"] = ex
    outcome = ex.run(JOB, BACKGROUND_MODE)
    assert second_outcome == ["concurrency_limit"]
    assert outcome.record.status == SUCCEEDED
    assert ex.record("req-0402") is None  # never admitted


def test_a_duplicate_run_of_a_running_job_starts_no_second_execution() -> None:
    holder: dict[str, BoundedExecutor] = {}
    seen: list[str] = []

    def reenter(job_id: str, attempt: Attempt, n: int) -> str:
        seen.append(holder["ex"].run(job_id, BACKGROUND_MODE).reason)
        return "once"

    work = Calls(reenter)
    ex = executor(work)
    holder["ex"] = ex
    outcome = ex.run(JOB, BACKGROUND_MODE)
    assert seen == ["already_running"]
    assert work.count == 1
    assert outcome.record.result == "once"


def test_job_limit_refuses_a_new_job_once_the_store_is_full() -> None:
    ex = executor(Calls(ok), limits=Limits(max_jobs=1))
    assert ex.run("req-0501", BACKGROUND_MODE).record.status == SUCCEEDED
    assert ex.run("req-0502", BACKGROUND_MODE).reason == "job_limit"


def test_manual_mode_jobs_are_never_run_here() -> None:
    work = Calls(ok)
    ex = executor(work)
    outcome = ex.run(JOB, "manual_ide")
    assert (outcome.started, outcome.reason) == (False, "manual_mode_not_offered")
    assert work.count == 0
    assert ex.record(JOB) is None


def test_start_from_the_existing_seam_reports_the_outcome() -> None:
    work = Calls(ok)
    request_id = uuid.uuid4()
    outcome = executor(work).start(request_id)
    assert (outcome.started, outcome.reason) == (True, "succeeded")
    assert work.count == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_attempts": 0},
        {"max_attempts": 6},
        {"max_concurrent": 0},
        {"max_jobs": 1001},
        {"attempt_seconds": 0.0},
        {"attempt_seconds": 301.0},
        {"backoff_seconds": (-1.0,)},
    ],
)
def test_limits_outside_their_bounds_are_refused(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        Limits(**kwargs)  # type: ignore[arg-type]
