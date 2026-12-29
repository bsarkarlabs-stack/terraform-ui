"""Background execution seam (E.9-2). Nothing in the platform starts an agent by itself.

- BackgroundExecutor is the abstract base. An implementation tries to start agent work for one queued background job.
- NotConfigured is the only implementation in Stage E. It starts nothing and reports the reason NotConfigured.
- offer_queued_job asks an executor about one queued job. Manual IDE jobs are never offered. When the executor does not
  start the job, the job stays queued and the reason is written to request_events (execution_mode background_agent).

No code path in the platform calls offer_queued_job yet. It is the seam for a later, owner-approved executor.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass

from sqlalchemy import Connection, insert, select

from app.db.schema import jobs, request_events, requests

NOT_CONFIGURED = "NotConfigured"
BACKGROUND_MODE = "background_agent"
SYSTEM_ACTOR = "background_executor"


@dataclass(frozen=True)
class StartOutcome:
    started: bool
    reason: str


class BackgroundExecutor(ABC):
    """Starts agent work for the queued background job of one request."""

    @abstractmethod
    def start(self, request_id: uuid.UUID) -> StartOutcome:
        """Return whether the work started. A missing executor is a normal outcome, not an exception."""


class NotConfigured(BackgroundExecutor):
    """No background executor is configured in Stage E. Records that fact and starts nothing."""

    def start(self, request_id: uuid.UUID) -> StartOutcome:
        return StartOutcome(started=False, reason=NOT_CONFIGURED)


def offer_queued_job(
    conn: Connection, project_id: uuid.UUID, request_id: uuid.UUID, executor: BackgroundExecutor
) -> StartOutcome | None:
    """Offer the queued job of one request to the executor.

    Returns None when the request has no queued background job (a manual IDE job is never offered).
    Otherwise returns the executor's outcome. A job that did not start stays queued, and the reason is kept in
    request_events with the request's current state (no state change).
    """
    job = conn.execute(
        select(jobs.c.id).where(
            jobs.c.project_id == project_id,
            jobs.c.request_id == request_id,
            jobs.c.status == "queued",
            jobs.c.execution_mode == BACKGROUND_MODE,
        )
    ).first()
    if job is None:
        return None
    outcome = executor.start(request_id)
    if outcome.started:
        return outcome  # a later stage owns the job transitions for a started job
    state = conn.execute(
        select(requests.c.state).where(requests.c.project_id == project_id, requests.c.id == request_id)
    ).scalar_one()
    conn.execute(
        insert(request_events).values(
            project_id=project_id,
            request_id=request_id,
            from_state=state,
            to_state=state,
            actor_type="system",
            actor_id=SYSTEM_ACTOR,
            execution_mode=BACKGROUND_MODE,
            reason=outcome.reason[:200],
        )
    )
    return outcome
