"""Stage E04: simulated agent loss, read back as one timeline with visible platform event IDs.

The recovery writes (agent.lost, lease.expired, retry queued, reclaim, diff accepted) belong to request_queue and the
store. This module only reads what they committed, orders it by platform event ID (the SSE cursor, sbe-data) and
checks the rules a tester can state in words:

- event IDs are unique and strictly increasing;
- at most one agent.lost for one (request, agent session);
- at most one lease.expired for one (request, job attempt);
- request.retry_queued only after a lease.expired of the same request;
- every expiry is followed by a new attempt.started before the next diff is submitted.

Rows are read only for one project and one request, so a caller can never see another project's events.
The payload column is not read: it can hold progress text and is shown by the event stream, not here.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, select

from app.db.schema import code_revisions, job_attempts, leases, platform_events, requests

RECOVERY_EVENT_TYPES = frozenset(
    {
        "request.claimed",
        "attempt.started",
        "attempt.finished",
        "agent.lost",
        "lease.expired",
        "request.retry_queued",
        "request.diff_submitted",
        "request.released",
        "request.failed",
    }
)


@dataclass(frozen=True)
class TimelineEvent:
    event_id: int  # the platform event ID the SSE stream shows
    event_type: str
    request_id: uuid.UUID | None
    agent_session_id: uuid.UUID | None
    job_attempt_id: uuid.UUID | None
    created_at: datetime


def load_timeline(conn: Connection, project_id: uuid.UUID, request_id: uuid.UUID) -> list[TimelineEvent]:
    """The recovery events of one request in this project, oldest first. Read only; never writes."""
    rows = conn.execute(
        select(
            platform_events.c.id,
            platform_events.c.event_type,
            platform_events.c.request_id,
            platform_events.c.agent_session_id,
            platform_events.c.job_attempt_id,
            platform_events.c.created_at,
        )
        .where(
            platform_events.c.project_id == project_id,
            platform_events.c.request_id == request_id,
            platform_events.c.event_type.in_(sorted(RECOVERY_EVENT_TYPES)),
        )
        .order_by(platform_events.c.id)
    ).all()
    return [
        TimelineEvent(
            event_id=int(row.id),
            event_type=row.event_type,
            request_id=row.request_id,
            agent_session_id=row.agent_session_id,
            job_attempt_id=row.job_attempt_id,
            created_at=row.created_at,
        )
        for row in rows
    ]


def check_timeline(events: Sequence[TimelineEvent]) -> list[str]:
    """Rule violations in order of event ID. An empty list means the timeline is consistent with the rules above."""
    problems: list[str] = []
    previous = 0
    lost_by_session: Counter[tuple[uuid.UUID | None, uuid.UUID | None]] = Counter()
    expired_by_attempt: Counter[tuple[uuid.UUID | None, uuid.UUID | None]] = Counter()
    awaiting_retry = False  # a lease.expired has no request.retry_queued after it yet
    awaiting_attempt = False  # a retry is queued and no attempt.started has followed it yet
    for event in events:
        if event.event_id <= previous:
            problems.append(f"event {event.event_id} is not strictly increasing")
        previous = max(previous, event.event_id)
        if event.event_type == "agent.lost":
            key = (event.request_id, event.agent_session_id)
            lost_by_session[key] += 1
            if lost_by_session[key] > 1:
                problems.append(f"event {event.event_id}: a second agent.lost for one session")
        elif event.event_type == "lease.expired":
            key = (event.request_id, event.job_attempt_id)
            expired_by_attempt[key] += 1
            if expired_by_attempt[key] > 1:
                problems.append(f"event {event.event_id}: a second lease.expired for one attempt")
            awaiting_retry = True
        elif event.event_type == "request.retry_queued":
            if not awaiting_retry:
                problems.append(f"event {event.event_id}: request.retry_queued without a lease.expired before it")
            awaiting_retry = False
            awaiting_attempt = True
        elif event.event_type == "attempt.started":
            awaiting_attempt = False
        elif event.event_type == "request.diff_submitted" and (awaiting_retry or awaiting_attempt):
            problems.append(f"event {event.event_id}: a diff was submitted after an expiry with no new attempt")
    return problems


def count_by_type(events: Sequence[TimelineEvent]) -> dict[str, int]:
    """Row counts per event type, sorted by type name, for the acceptance table."""
    counts = Counter(event.event_type for event in events)
    return dict(sorted(counts.items()))


def recovery_row_counts(conn: Connection, project_id: uuid.UUID, request_id: uuid.UUID) -> dict[str, Any]:
    """Counts of the rows that record one request's work: leases by release reason, attempts by status, diffs.

    A request that is not in this project yields zero rows everywhere, the same answer as a request that does not exist.
    """
    in_project = (requests.c.id == request_id) & (requests.c.project_id == project_id)
    if conn.execute(select(requests.c.id).where(in_project)).first() is None:
        return {"leases": {}, "job_attempts": {}, "code_revisions": 0}
    lease_rows = conn.execute(
        select(leases.c.release_reason).where(leases.c.request_id == request_id, leases.c.project_id == project_id)
    ).all()
    attempt_rows = conn.execute(
        select(job_attempts.c.status).where(
            job_attempts.c.request_id == request_id, job_attempts.c.project_id == project_id
        )
    ).all()
    revision_count = conn.execute(
        select(code_revisions.c.id).where(
            code_revisions.c.request_id == request_id, code_revisions.c.project_id == project_id
        )
    ).all()
    return {
        "leases": dict(sorted(Counter(row.release_reason or "open" for row in lease_rows).items())),
        "job_attempts": dict(sorted(Counter(row.status for row in attempt_rows).items())),
        "code_revisions": len(revision_count),
    }
