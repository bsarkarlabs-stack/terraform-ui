"""Stage J.6 (Cursor background agent execution, phase 2): T-J6-01 and T-J6-02.

Source: docs/design/stage-j-plan.md (section 3, rows T-J6-01 and T-J6-02) and .claude/tasks/leads/lead-stage-j.md.
Stage E only has the NotConfigured seam (app/services/background_executor.py). No executor, retry, cancel or timeout
logic exists, so both tests are strict xfail and fail on import until J.6 is built.
Simulated executor only: no Cursor, no network, no billing.
"""

from __future__ import annotations

import pytest

XFAIL_REASON = "J.6 not implemented; no phase file"


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j6_01_retried_or_cancelled_twice_gives_one_execution_and_one_audit_trail() -> None:
    # T-J6-01: a background run that is retried or cancelled twice produces one execution and one audit trail.
    from app.services.background_runs import BackgroundRunner  # not built yet

    runner = BackgroundRunner(executor=_CountingExecutor())
    run = runner.start(job_key="request-1")
    runner.retry(run.run_id)
    runner.retry(run.run_id)
    runner.cancel(run.run_id)
    runner.cancel(run.run_id)

    assert runner.executions_started(run.run_id) == 1
    assert runner.audit_trail(run.run_id) == ["started", "retry_ignored", "retry_ignored", "cancelled"]


@pytest.mark.xfail(strict=True, reason=XFAIL_REASON)
def test_t_j6_02_run_past_its_timeout_is_stopped_marked_failed_and_releases_its_lease() -> None:
    # T-J6-02: a background run that exceeds its timeout is stopped and marked failed, with the lease released.
    from app.services.background_runs import BackgroundRunner  # not built yet

    clock = _ManualClock()
    runner = BackgroundRunner(executor=_CountingExecutor(), clock=clock, timeout_seconds=60)
    run = runner.start(job_key="request-2")
    clock.advance(61)
    runner.tick()

    assert runner.status(run.run_id) == "failed"
    assert runner.stopped(run.run_id) is True
    assert runner.lease_held(run.run_id) is False


class _CountingExecutor:
    """Simulated executor: records calls and never reaches a real agent."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def start(self, job_key: str) -> None:
        self.calls.append(job_key)


class _ManualClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds
