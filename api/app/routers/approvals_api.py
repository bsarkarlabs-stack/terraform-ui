"""Saved plan, simulated plan run, and approval (G02, G04). Off unless plan_and_approval is on (D-035): 404 otherwise.

Routes (the contract the plan review page uses, web/lib/api/plan-review.ts):
- GET  /api/v1/projects/{slug}/requests/{code}/plan            the newest plan, its state and any stale reason
- POST /api/v1/projects/{slug}/requests/{code}/plan/simulate   run the SIMULATED plan for the newest commit, once per
       commit and inputs (also needs simulated_apply). Needs create_request. The real planning interface stays off.
- POST /api/v1/projects/{slug}/requests/{code}/plan/approve    approve one plan, body {plan_id}
- POST /api/v1/projects/{slug}/requests/{code}/plan/reject     reject one plan, body {plan_id, reason}

The approver is always the authenticated session user. A hidden request answers 404. A plan that no longer matches the
request (new commit, target, state identity or inputs) is stale and cannot be approved. A refused decision is audited
and answers with its fixed reason. A technical failure of the plan run is not a rejection: it answers 409 with kind
"technical_failure" and records no decision. No raw plan is returned: the response carries the sanitized summary only.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.db.schema import plan_records, requests, users
from app.feature_flags import feature_enabled, require_feature
from app.services.approval_db import (
    PlanView,
    RequestFacts,
    create_simulated_plan,
    current_binding,
    decide,
    latest_plan_view,
    plan_stale_reason,
    refuse_decision,
)
from app.services.approval_policy import REASON_LIMIT
from app.services.plan_execution import select_executor
from app.services.requests_db import get_request
from app.services.simulated_plan import is_expired, stale_reason

router = APIRouter(
    prefix="/api/v1/projects/{slug}/requests/{code}",
    tags=["approvals"],
    dependencies=[Depends(require_feature("plan_and_approval"))],
)

REFUSAL_STATUS = {
    "self_approval": 403,
    "not_an_independent_approver": 403,
    "unknown_plan": 404,
    "plan_superseded": 409,
    "plan_expired": 409,
    "plan_stale": 409,
    "already_decided": 409,
}
SIMULATE_REFUSAL_STATUS = {"unknown_request": 404, "no_local_commit": 409, "state_identity_missing": 409}
WORKFLOW_REF = "simulated (no workflow)"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlanCounts(BaseModel):
    create: int
    update: int
    replace: int
    destroy: int


class PlanOut(BaseModel):
    id: uuid.UUID
    state: Literal["awaiting_approval", "approved", "rejected", "stale", "expired"]
    target_key: str
    source_commit: str
    workflow_ref: str
    counts: PlanCounts
    requested_by: str | None
    approved_by: str | None
    rejected_by: str | None
    rejection_reason: str | None
    stale_reason: str | None
    expires_at: datetime
    simulated: bool
    operation_id: str | None


class DecisionIn(_Strict):
    plan_id: uuid.UUID


class RejectIn(_Strict):
    plan_id: uuid.UUID
    reason: str = Field(default="", max_length=REASON_LIMIT)


class DecisionOut(BaseModel):
    plan_id: uuid.UUID
    approval_id: uuid.UUID | None
    decision: str


def _request_uuid(conn: Connection, project_id: uuid.UUID, code: str) -> uuid.UUID:
    found = conn.execute(
        select(requests.c.id).where(requests.c.project_id == project_id, requests.c.code == code)
    ).scalar_one_or_none()
    if found is None:
        raise HTTPException(status_code=404, detail="Not found")
    return found


def _logins(conn: Connection, ids: list[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    wanted = [item for item in ids if item is not None]
    if not wanted:
        return {}
    rows = conn.execute(select(users.c.id, users.c.login).where(users.c.id.in_(wanted))).all()
    return {row.id: row.login for row in rows}


def _plan_out(conn: Connection, facts: RequestFacts, view: PlanView, now: datetime) -> PlanOut:
    stale = stale_reason(view.stored, current_binding(facts), is_latest=view.is_latest)
    logins = _logins(conn, [view.requested_by_user_id, view.approval_approver_id])
    approver = None if view.approval_approver_id is None else logins.get(view.approval_approver_id)
    if stale is not None:
        state = "stale"
    elif view.approval_decision == "approved" and view.approval_expires_at and now < view.approval_expires_at:
        state = "approved"
    elif view.approval_decision == "rejected":
        state = "rejected"
    elif view.approval_decision == "approved" or is_expired(view.expires_at, now):
        state = "expired"
    else:
        state = "awaiting_approval"
    return PlanOut(
        id=view.plan_id,
        state=state,
        target_key=view.target_key,
        source_commit=view.commit_sha,
        workflow_ref=WORKFLOW_REF,
        counts=PlanCounts(
            create=view.counts["create"],
            update=view.counts["change"],
            replace=view.counts["replace"],
            destroy=view.counts["destroy"],
        ),
        requested_by=None if view.requested_by_user_id is None else logins.get(view.requested_by_user_id),
        approved_by=approver if view.approval_decision == "approved" else None,
        rejected_by=approver if view.approval_decision == "rejected" else None,
        rejection_reason=view.approval_reason if view.approval_decision == "rejected" else None,
        stale_reason=stale,
        expires_at=view.expires_at,
        simulated=True,
        operation_id=None,
    )


@router.get("/plan", response_model=PlanOut)
def get_plan(
    request: Request,
    code: str = Path(..., max_length=32),
    ctx: ProjectContext = Depends(require_project("read")),
) -> PlanOut:
    now = datetime.now(UTC)
    with runtime_engine(request).connect() as conn:
        get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))  # 404 when hidden
        found = latest_plan_view(conn, ctx.project_id, code)
        if found is None:
            raise HTTPException(status_code=404, detail="Not found")
        facts, view = found
        return _plan_out(conn, facts, view, now)


@router.post(
    "/plan/simulate",
    response_model=PlanOut,
    status_code=201,
    dependencies=[Depends(require_feature("simulated_apply"))],
)
def simulate_plan(
    request: Request,
    response: Response,
    code: str = Path(..., max_length=32),
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> PlanOut:
    now = datetime.now(UTC)
    executor = select_executor(feature_enabled(request, "real_terraform_plan"))
    refusal_detail: dict[str, str] | None = None
    status = 201
    with runtime_engine(request).begin() as conn:
        get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))  # 404 when hidden
        result = create_simulated_plan(
            conn,
            project_id=ctx.project_id,
            code=code,
            executor=executor,
            now=now,
            audit_login=ctx.identity.login,
        )
        if result.refusal is not None:
            status = SIMULATE_REFUSAL_STATUS.get(result.refusal, 409)
            refusal_detail = {"kind": "refused", "reason": result.refusal}
        elif result.failure is not None:
            status = 409
            refusal_detail = {"kind": "technical_failure", "reason": result.failure}
        else:
            found = latest_plan_view(conn, ctx.project_id, code)
            if found is None:
                raise HTTPException(status_code=409, detail={"kind": "refused", "reason": "no_plan"})
            facts, view = found
            body = _plan_out(conn, facts, view, now)
            if not result.created:
                status = 200
    # Raised after the transaction committed, so the audit row of a refused or failed run is kept.
    if refusal_detail is not None:
        raise HTTPException(status_code=status, detail=refusal_detail)
    response.status_code = status
    return body


@router.post("/plan/approve", response_model=DecisionOut)
def approve_plan(
    body: DecisionIn,
    request: Request,
    code: str = Path(..., max_length=32),
    ctx: ProjectContext = Depends(require_project("create_request")),
    _idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
) -> DecisionOut:
    # The decision is unique per plan in the database, so a repeated call is answered already_decided (409).
    # The header is accepted for the page's retry safety and is not stored.
    return _decide(request, ctx, code, body.plan_id, "approved", "")


@router.post("/plan/reject", response_model=DecisionOut)
def reject_plan(
    body: RejectIn,
    request: Request,
    code: str = Path(..., max_length=32),
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> DecisionOut:
    return _decide(request, ctx, code, body.plan_id, "rejected", body.reason)


def _decide(
    request: Request,
    ctx: ProjectContext,
    code: str,
    plan_id: uuid.UUID,
    decision: Literal["approved", "rejected"],
    reason: str,
) -> DecisionOut:
    now = datetime.now(UTC)
    with runtime_engine(request).begin() as conn:
        get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))  # 404 when hidden
        request_id = _request_uuid(conn, ctx.project_id, code)
        owned = conn.execute(
            select(plan_records.c.id).where(plan_records.c.id == plan_id, plan_records.c.request_id == request_id)
        ).first()
        if owned is None:
            raise HTTPException(status_code=404, detail="Not found")
        if decision == "approved" and plan_stale_reason(conn, ctx.project_id, plan_id) is not None:
            # A plan that no longer matches the request cannot be approved. The refusal is audited and kept.
            result = refuse_decision(
                conn,
                project_id=ctx.project_id,
                request_id=request_id,
                audit_login=ctx.identity.login,
                refusal="plan_stale",
                decision=decision,
            )
        else:
            result = decide(
                conn,
                project_id=ctx.project_id,
                plan_record_id=plan_id,
                approver_user_id=ctx.identity.user_id,
                decision=decision,
                reason=reason,
                now=now,
                audit_login=ctx.identity.login,
            )
    # Raised after the transaction committed, so the audit row of a refusal is kept.
    if result.refusal is not None:
        raise HTTPException(status_code=REFUSAL_STATUS.get(result.refusal, 409), detail=result.refusal)
    return DecisionOut(plan_id=plan_id, approval_id=result.approval_id, decision=decision)
