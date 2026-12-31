"""B.6 recovery loop: repeats on its interval and keeps running after a failed pass (app.main._sweep_loop).

Host note: importing app.main pulls in hcl2 -> regex, which an Application Control policy blocks on the Windows
host. This file therefore runs in the Compose test container only (NOT RUN on host).
"""

from __future__ import annotations

import asyncio
import logging

import pytest

from app.main import _sweep_loop

PASS_RESULT = {"recovered": 0, "lost_sessions": 0, "orphans_removed": 0}
PASS_TIMEOUT_SECONDS = 2.0
INTERVAL_SECONDS = 0.01


class CountingQueue:
    """A fake queue. Each sweep_all call counts one pass; the first pass raises when fail_first is set."""

    def __init__(self, fail_first: bool = False) -> None:
        self.passes = 0
        self.fail_first = fail_first

    def sweep_all(self) -> dict[str, int]:
        self.passes += 1
        if self.fail_first and self.passes == 1:
            raise RuntimeError("simulated recovery failure")
        return dict(PASS_RESULT)


async def _run_loop_until(queue: CountingQueue, passes: int) -> int:
    """Runs the real loop until it has made the wanted number of passes, then stops it. Returns the pass count
    seen after the loop has been cancelled and awaited."""
    loop = asyncio.get_running_loop()
    task = asyncio.create_task(_sweep_loop(queue, INTERVAL_SECONDS))  # type: ignore[arg-type]
    deadline = loop.time() + PASS_TIMEOUT_SECONDS
    try:
        while queue.passes < passes and loop.time() < deadline:
            await asyncio.sleep(0.005)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    await asyncio.sleep(0.05)  # a pass already running in its worker thread finishes first
    settled = queue.passes
    await asyncio.sleep(INTERVAL_SECONDS * 5)
    assert queue.passes == settled, "the loop kept running after it was cancelled"
    return settled


def test_sweep_loop_repeats_on_every_interval() -> None:
    queue = CountingQueue()

    passes = asyncio.run(_run_loop_until(queue, passes=3))

    assert passes >= 2
    assert queue.passes == passes


def test_a_pass_that_raises_is_logged_and_the_loop_runs_the_next_pass(caplog: pytest.LogCaptureFixture) -> None:
    queue = CountingQueue(fail_first=True)

    with caplog.at_level(logging.ERROR, logger="app.main"):
        passes = asyncio.run(_run_loop_until(queue, passes=2))

    assert passes >= 2  # the first pass raised; the loop still made a second pass
    failed = [record for record in caplog.records if record.getMessage().startswith("recovery pass failed")]
    assert len(failed) == 1
    assert failed[0].levelno == logging.ERROR
