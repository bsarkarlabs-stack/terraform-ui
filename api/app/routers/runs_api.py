"""Read-only run timeline for simulated apply (G03).

Off unless the `simulated_apply` feature is on (D-035): the route answers 404. Project-scoped through
require_project("read"). The app reads the service from `app.state.simulated_apply`; without it the route answers 404.
Only sanitized events are returned: ids, fixed reasons, statuses and integer counts. Callbacks are not exposed over
HTTP. They are verified inside the simulated dispatch path only.

Not included in app.main yet: the router must be registered there by Laptop 1 when the G02 approval path is wired.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel

from app.auth.rbac import require_project
from app.feature_flags import require_feature
from app.services.simulated_apply import ApplyRefused, SimulatedApplyService

router = APIRouter(
    prefix="/api/v1/projects/{slug}/runs",
    tags=["runs"],
    dependencies=[Depends(require_feature("simulated_apply")), Depends(require_project("read"))],
)


class TimelineEventOut(BaseModel):
    seq: int
    event: str
    status: str
    reason: str | None
    run_id: int | None
    summary: dict[str, int] | None


class TimelineOut(BaseModel):
    operation_id: str
    status: str
    simulated: Literal[True] = True
    events: list[TimelineEventOut]


@router.get("/{operation_id}/timeline", response_model=TimelineOut)
def run_timeline(
    request: Request,
    slug: str = Path(..., max_length=64),
    operation_id: str = Path(..., pattern=r"^[0-9a-f]{32}$"),
) -> TimelineOut:
    service: SimulatedApplyService | None = getattr(request.app.state, "simulated_apply", None)
    if service is None:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        status, events = service.timeline(operation_id, project_slug=slug)
    except ApplyRefused as error:
        raise HTTPException(status_code=404, detail="Not found") from error
    return TimelineOut(
        operation_id=operation_id,
        status=status,
        events=[
            TimelineEventOut(
                seq=event.seq,
                event=event.event,
                status=event.status,
                reason=event.reason,
                run_id=event.run_id,
                summary=dict(event.summary) if event.summary is not None else None,
            )
            for event in events
        ],
    )
