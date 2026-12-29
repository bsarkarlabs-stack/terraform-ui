"""Background sync for discovery (phase 02d, D.8). One scheduler thread per process. The platform runs one worker.

- start_scheduler returns None when SBE_DISCOVERY_MINUTES is 0 (the schedule is disabled). Otherwise a daemon thread
  wakes every TICK_SECONDS, sweeps the runs that were interrupted (R6, sweep_stale_runs), starts the scheduled runs for
  the current slot (start_scheduled_runs) and runs them. Each run is serialised per target (R1, the same lock the
  manual runs use).
- Two processes may both run a scheduler. The slot key in the database lets only one of them start a slot for a
  target, and only the process that inserted the run executes it.
- A failed tick is logged by exception class name only, never by message.
- No Celery and no Redis: the state is the discovery_runs table.
"""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import Engine

from app.services.inventory import (
    STALE_RUN_MINUTES,
    Collector,
    execute_run,
    start_scheduled_runs,
    sweep_stale_runs,
)

TICK_SECONDS: Final = 30.0
THREAD_NAME: Final = "sbe-discovery-scheduler"

logger = logging.getLogger(__name__)


class DiscoveryScheduler:
    def __init__(
        self,
        engine: Engine,
        minutes: int,
        *,
        collect: Collector | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        tick_seconds: float = TICK_SECONDS,
        stale_minutes: int = STALE_RUN_MINUTES,
    ) -> None:
        if minutes <= 0:
            raise ValueError("the scheduler needs a positive number of minutes")
        if stale_minutes <= 0:
            raise ValueError("the stale-run threshold needs a positive number of minutes")
        self._engine = engine
        self._minutes = minutes
        self._collect = collect
        self._clock = clock
        self._tick_seconds = tick_seconds
        self._stale_minutes = stale_minutes
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def run_once(self) -> list[uuid.UUID]:
        """Sweep interrupted runs, start this slot's runs and execute the ones this process started. Returns the runs
        it started."""
        sweep_stale_runs(self._engine, self._clock(), self._stale_minutes)
        runs = start_scheduled_runs(self._engine, self._clock(), self._minutes)
        for run_id in runs:
            execute_run(self._engine, run_id, collect=self._collect)
        return runs

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, name=THREAD_NAME, daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.run_once()
            except Exception as exc:  # recorded by class name only; the message may name a target
                logger.warning("scheduled discovery tick failed: %s", type(exc).__name__)
            self._stop.wait(self._tick_seconds)


def start_scheduler(engine: Engine, minutes: int, *, collect: Collector | None = None) -> DiscoveryScheduler | None:
    """Start the scheduler for SBE_DISCOVERY_MINUTES. 0 disables it and returns None."""
    if minutes <= 0:
        return None
    scheduler = DiscoveryScheduler(engine, minutes, collect=collect)
    scheduler.start()
    return scheduler
