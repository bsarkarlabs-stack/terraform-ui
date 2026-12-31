"""Stage E04: the recovery timeline of one request after simulated agent loss. Read only.

GET /api/v1/projects/{slug}/requests/{code}/recovery-timeline returns the recovery events of the request in platform
event ID order, the row counts behind them and any rule violations found by agent_loss.check_timeline.

Permissions and visibility:
- require_project("read"): a non-member gets the same refusal as on every project route.
- An unknown request, a request of another project and a request whose target the caller cannot read all answer 404,
  so the response never shows that the code exists elsewhere.
- The event payload is not returned. Only IDs, types and times are.

Mounting: this router is not included in app/main.py. It becomes reachable only when Laptop 1 registers an
`agent_recovery` feature in app/feature_flags.py (off by default, D-035) and includes this router in app/main.py.
Until then the route does not exist, which is the flag-off behaviour.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.db.schema import requests
from app.feature_flags import require_feature
from app.services.agent_loss import check_timeline, count_by_type, load_timeline, recovery_row_counts

# require_feature answers 404 while the flag is off (D-035). The name must be registered in FEATURES first.
router = APIRouter(
    prefix="/api/v1/projects/{slug}",
    tags=["agent-recovery"],
    dependencies=[Depends(require_feature("agent_recovery"))],
)


class TimelineEventOut(BaseModel):
    id: int  # the platform event ID (the SSE cursor)
    type: str
    agent_session_id: str | None
    job_attempt_id: str | None
    created_at: datetime


class RecoveryTimelineOut(BaseModel):
    request_code: str
    events: list[TimelineEventOut]
    counts_by_type: dict[str, int]
    rows: dict[str, Any]  # leases by release reason, job attempts by status, code revision count
    rule_violations: list[str]  # empty when the timeline follows the E04 rules


@router.get("/requests/{code}/recovery-timeline", response_model=RecoveryTimelineOut)
def recovery_timeline(
    code: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> dict[str, Any]:
    with runtime_engine(request).connect() as conn:
        row = conn.execute(
            select(requests.c.id, requests.c.target_id).where(
                requests.c.code == code, requests.c.project_id == ctx.project_id
            )
        ).first()
        visible = visible_target_ids(conn, ctx, "read")
        if row is None or (visible is not None and row.target_id not in visible):
            raise HTTPException(status_code=404, detail="Not found")
        events = load_timeline(conn, ctx.project_id, row.id)
        rows = recovery_row_counts(conn, ctx.project_id, row.id)
    return {
        "request_code": code,
        "events": [
            {
                "id": event.event_id,
                "type": event.event_type,
                "agent_session_id": None if event.agent_session_id is None else str(event.agent_session_id),
                "job_attempt_id": None if event.job_attempt_id is None else str(event.job_attempt_id),
                "created_at": event.created_at,
            }
            for event in events
        ],
        "counts_by_type": count_by_type(events),
        "rows": rows,
        "rule_violations": check_timeline(events),
    }
