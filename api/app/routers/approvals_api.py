"""Saved-plan review and approval (G02).

Off unless the `plan_and_approval` feature is on (D-035): every route answers 404.

- GET  /api/v1/projects/{slug}/requests/{code}/plans/latest       the newest saved plan and its decision (metadata only)
- POST /api/v1/projects/{slug}/requests/{code}/plans/{plan_id}/decision   approve or reject one plan

The approver is always the authenticated session user, never a field of the body. A hidden request answers 404. A
refused decision is audited and answers with its fixed reason code. No plan content and no raw digest-derived value
beyond the saved digest is returned.

Not included in app.main yet: Laptop 1 (Kavya) registers this router when the G02 path is wired.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.db.schema import approvals, plan_records, requests
from app.feature_flags import require_feature
from app.services.approval_db import decide
from app.services.approval_policy import REASON_LIMIT
from app.services.requests_db import get_request

router = APIRouter(
    prefix="/api/v1/projects/{slug}/requests/{code}/plans",
    tags=["approvals"],
    dependencies=[Depends(require_feature("plan_and_approval"))],
)

REFUSAL_STATUS = {
    "self_approval": 403,
    "not_an_independent_approver": 403,
    "unknown_plan": 404,
    "plan_superseded": 409,
    "plan_expired": 409,
    "already_decided": 409,
}


class SummaryOut(BaseModel):
    create: int
    change: int
    replace: int
    destroy: int


class ApprovalOut(BaseModel):
    approval_id: uuid.UUID
    decision: str
    approver_id: uuid.UUID
    expires_at: datetime


class PlanOut(BaseModel):
    plan_id: uuid.UUID
    sequence: int
    plan_digest: str
    commit_sha: str
    summary: SummaryOut
    expires_at: datetime
    approval: ApprovalOut | None


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected"]
    reason: str = Field(default="", max_length=REASON_LIMIT)


class DecisionOut(BaseModel):
    plan_id: uuid.UUID
    approval_id: uuid.UUID
    decision: str


def _request_uuid(conn: Connection, project_id: uuid.UUID, code: str) -> uuid.UUID:
    found = conn.execute(
        select(requests.c.id).where(requests.c.project_id == project_id, requests.c.code == code)
    ).scalar_one_or_none()
    if found is None:
        raise HTTPException(status_code=404, detail="Not found")
    return found


@router.get("/latest", response_model=PlanOut)
def latest_plan(
    request: Request,
    code: str = Path(..., max_length=32),
    ctx: ProjectContext = Depends(require_project("read")),
) -> PlanOut:
    with runtime_engine(request).connect() as conn:
        get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))  # 404 when hidden
        request_id = _request_uuid(conn, ctx.project_id, code)
        plan = conn.execute(
            select(
                plan_records.c.id,
                plan_records.c.sequence,
                plan_records.c.plan_digest,
                plan_records.c.commit_sha,
                plan_records.c.summary,
                plan_records.c.expires_at,
            )
            .where(plan_records.c.request_id == request_id)
            .order_by(plan_records.c.sequence.desc())
            .limit(1)
        ).first()
        if plan is None:
            raise HTTPException(status_code=404, detail="Not found")
        approval = conn.execute(
            select(approvals.c.id, approvals.c.decision, approvals.c.approver_user_id, approvals.c.expires_at).where(
                approvals.c.plan_record_id == plan.id
            )
        ).first()
    return PlanOut(
        plan_id=plan.id,
        sequence=plan.sequence,
        plan_digest=plan.plan_digest,
        commit_sha=plan.commit_sha,
        summary=SummaryOut(**{key: int(plan.summary[key]) for key in ("create", "change", "replace", "destroy")}),
        expires_at=plan.expires_at,
        approval=None
        if approval is None
        else ApprovalOut(
            approval_id=approval.id,
            decision=approval.decision,
            approver_id=approval.approver_user_id,
            expires_at=approval.expires_at,
        ),
    )


@router.post("/{plan_id}/decision", response_model=DecisionOut)
def decide_plan(
    body: DecisionIn,
    request: Request,
    plan_id: uuid.UUID,
    code: str = Path(..., max_length=32),
    ctx: ProjectContext = Depends(require_project("read")),
) -> DecisionOut:
    with runtime_engine(request).begin() as conn:
        get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))  # 404 when hidden
        request_id = _request_uuid(conn, ctx.project_id, code)
        owned = conn.execute(
            select(plan_records.c.id).where(plan_records.c.id == plan_id, plan_records.c.request_id == request_id)
        ).first()
        if owned is None:
            raise HTTPException(status_code=404, detail="Not found")
        result = decide(
            conn,
            project_id=ctx.project_id,
            plan_record_id=plan_id,
            approver_user_id=ctx.identity.user_id,
            decision=body.decision,
            reason=body.reason,
            now=datetime.now(UTC),
            audit_login=ctx.identity.login,
        )
    # Raised after the transaction committed, so the audit row of a refusal is kept.
    if result.refusal is not None:
        raise HTTPException(status_code=REFUSAL_STATUS.get(result.refusal, 409), detail=result.refusal)
    return DecisionOut(plan_id=plan_id, approval_id=result.approval_id, decision=body.decision)  # type: ignore[arg-type]
