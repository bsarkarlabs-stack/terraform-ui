"""J01: background run routes for one request. Simulated work only. Off by default (flag `background_runs`, D-035).

- GET  /api/v1/projects/{slug}/requests/{code}/background-job          the latest background job and its attempts
- POST /api/v1/projects/{slug}/requests/{code}/background-job          queue one job (project admin)
- POST /api/v1/projects/{slug}/requests/{code}/background-job/run      offer it to the executor (project admin)
- POST /api/v1/projects/{slug}/requests/{code}/background-job/cancel   cancel a queued job (project admin)

Every write goes through the same server checks as the other routes: require_project, the flag, and 404 for a request
that is not in this project or that the caller cannot see. The run goes through offer_queued_job, so a job that does not
start is recorded in request_events with its reason, as in the service.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.db.schema import requests
from app.feature_flags import require_feature
from app.services.background_executor import offer_queued_job
from app.services.background_runs import (
    PostgresBackgroundExecutor,
    cancel_queued_job,
    job_view,
    queue_background_job,
    utc_now,
)
from app.services.executor_bounded import ExecutorDisabled

router = APIRouter(
    prefix="/api/v1/projects/{slug}",
    tags=["background-runs"],
    dependencies=[Depends(require_feature("background_runs"))],
)


class RunOut(BaseModel):
    started: bool
    reason: str
    job: dict[str, Any] | None


class CancelOut(BaseModel):
    cancelled: bool


def _request_id(request: Request, code: str, ctx: ProjectContext, permission: str) -> Any:
    """The request id of this project, or 404 when it is missing, in another project or not visible to the caller."""
    with runtime_engine(request).connect() as conn:
        row = conn.execute(
            select(requests.c.id, requests.c.target_id).where(
                requests.c.code == code, requests.c.project_id == ctx.project_id
            )
        ).first()
        visible = visible_target_ids(conn, ctx, permission)
    if row is None or (visible is not None and row.target_id not in visible):
        raise HTTPException(status_code=404, detail="Not found")
    return row.id


@router.get("/requests/{code}/background-job")
def get_background_job(
    code: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> dict[str, Any]:
    request_id = _request_id(request, code, ctx, "read")
    view = job_view(runtime_engine(request), ctx.project_id, request_id)
    if view is None:
        raise HTTPException(status_code=404, detail="Not found")
    return view


@router.post("/requests/{code}/background-job", status_code=201)
def queue_job(
    code: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> dict[str, Any]:
    request_id = _request_id(request, code, ctx, "manage_project")
    engine = runtime_engine(request)
    try:
        queue_background_job(engine, ctx.project_id, request_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return job_view(engine, ctx.project_id, request_id) or {}


@router.post("/requests/{code}/background-job/run", response_model=RunOut)
def run_job(
    code: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> dict[str, Any]:
    request_id = _request_id(request, code, ctx, "manage_project")
    engine = runtime_engine(request)
    settings = request.app.state.app_settings
    try:
        executor = PostgresBackgroundExecutor(
            engine, app_env=settings.app_env, features=settings.features, clock=utc_now
        )
    except ExecutorDisabled as exc:
        raise HTTPException(
            status_code=409, detail="Background execution is not available in this environment."
        ) from exc
    with engine.begin() as conn:
        outcome = offer_queued_job(conn, ctx.project_id, request_id, executor)
    if outcome is None:
        raise HTTPException(status_code=409, detail="This request has no queued background job.")
    return {
        "started": outcome.started,
        "reason": outcome.reason,
        "job": job_view(engine, ctx.project_id, request_id),
    }


@router.post("/requests/{code}/background-job/cancel", response_model=CancelOut)
def cancel_job(
    code: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> dict[str, bool]:
    request_id = _request_id(request, code, ctx, "manage_project")
    cancelled = cancel_queued_job(runtime_engine(request), ctx.project_id, request_id, utc_now())
    return {"cancelled": cancelled}
