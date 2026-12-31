"""Agent enrollment codes and session revocation (Stage E, E.12).

Permission rules, enforced here in FastAPI:
- Create an enrollment code and revoke a session: project admin of the project in the path only (manage_project).
  Anyone else gets 403 (or 404 when not a member), and the denial is audited by require_project.
- The plain enrollment code is returned in the response of the create call only. It is never stored or logged.
- A session is revoked only when it belongs to the project in the path; otherwise 404.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import projects
from app.routers.project_admin_api import _refuse_reference  # the shared reference refusal (labels and reasons)
from app.services.agent_enrollment import create_enrollment, revoke_session, rotate_agent

router = APIRouter(prefix="/api/v1/projects", tags=["agent-enrollment"])


class EnrollmentOut(BaseModel):
    code: str  # shown once
    session_credential: str  # shown once: the Cursor client presents it in the x-sbe-agent-session header
    expires_at: datetime


class RevokeIn(BaseModel):
    # Unknown fields are refused. The reason is a short free text for the audit row; it must not hold a secret.
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=120)


class RevokeOut(BaseModel):
    session_id: str
    status: str
    revoked_at: datetime


@router.post("/{slug}/agent-enrollments", response_model=EnrollmentOut, status_code=201)
def create_agent_enrollment(
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> EnrollmentOut:
    engine = runtime_engine(request)
    with engine.begin() as conn:
        enabled = conn.execute(select(projects.c.mcp_enabled).where(projects.c.id == ctx.project_id)).scalar_one()
        if not enabled:
            raise HTTPException(status_code=409, detail="Turn on MCP access for this project before creating a code.")
        created = create_enrollment(
            conn,
            project_id=ctx.project_id,
            user_id=ctx.identity.user_id,
            login=ctx.identity.login,
            now=datetime.now(UTC),
        )
    return EnrollmentOut(
        code=created.code,
        session_credential=created.session_credential,
        expires_at=created.expires_at,
    )


@router.post("/{slug}/agents/{agent_name}/rotate", response_model=EnrollmentOut, status_code=201)
def rotate_agent_credentials(
    agent_name: str,
    body: RevokeIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> EnrollmentOut:
    """Rotate one agent: its open sessions end (leases released as in revoke), and a new code and credential are
    returned once. The old credential stops working at once. Admin only; the reason is audited."""
    _refuse_reference(body.reason, "reason")
    if not (1 <= len(agent_name) <= 64):
        raise HTTPException(status_code=422, detail="agent name must be 1 to 64 characters")
    engine = runtime_engine(request)
    with engine.begin() as conn:
        enabled = conn.execute(select(projects.c.mcp_enabled).where(projects.c.id == ctx.project_id)).scalar_one()
        if not enabled:
            raise HTTPException(status_code=409, detail="Turn on MCP access for this project before rotating an agent.")
        rotated = rotate_agent(
            conn,
            project_id=ctx.project_id,
            agent_name=agent_name,
            reason=body.reason,
            now=datetime.now(UTC),
            actor_login=ctx.identity.login,
            user_id=ctx.identity.user_id,
        )
    if rotated is None:
        raise HTTPException(status_code=404, detail="not found")
    return EnrollmentOut(
        code=rotated.code,
        session_credential=rotated.session_credential,
        expires_at=rotated.expires_at,
    )


@router.post("/{slug}/agent-sessions/{session_id}/revoke", response_model=RevokeOut)
def revoke_agent_session(
    session_id: uuid.UUID,
    body: RevokeIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> RevokeOut:
    # B13: the reason is stored (revoked_reason) and audited, so it gets the same reference check as the project
    # labels: no account ID, no ARN and nothing that looks like a secret. Refused before any database work.
    _refuse_reference(body.reason, "reason")
    engine = runtime_engine(request)
    now = datetime.now(UTC)
    with engine.begin() as conn:
        result = revoke_session(
            conn,
            project_id=ctx.project_id,
            session_id=session_id,
            reason=body.reason,
            now=now,
            actor_login=ctx.identity.login,
        )
    if result is None:
        raise HTTPException(status_code=404, detail="not found")
    return RevokeOut(session_id=result["session_id"], status=result["status"], revoked_at=now)
