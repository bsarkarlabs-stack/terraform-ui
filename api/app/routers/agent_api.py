"""Stage E admin endpoints for agent enrollment and session revocation (phase 02e: E.12-1, E.12-3).

- POST /api/v1/projects/{slug}/agent-enrollments: a project admin creates one single-use enrollment code, valid for
  24 hours. The code is returned once. Only its digest is stored.
- POST /api/v1/projects/{slug}/agent-sessions/{session_id}/revoke: a project admin closes an agent session. Its open
  leases are released, so the requests return to Pending on the next recovery pass.

Both need the project's manage_project permission (admin). Every change is audited. No secret goes into the audit row.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import agent_sessions
from app.services import agent_sessions as sessions
from app.services.audit import record

router = APIRouter(prefix="/api/v1/projects", tags=["agents"])

NOT_FOUND = "Agent session not found."


class EnrollmentOut(BaseModel):
    code: str
    expires_at: str


class RevokeOut(BaseModel):
    session_id: str
    status: str
    leases_released: int


@router.post("/{slug}/agent-enrollments", response_model=EnrollmentOut, status_code=201)
def create_enrollment(
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> EnrollmentOut:
    engine = runtime_engine(request)
    with engine.begin() as conn:
        code, expires_at = sessions.create_enrollment_code(
            conn, ctx.project_id, ctx.identity.user_id, datetime.now(UTC)
        )
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="agent_enrollment.created",
            outcome="allowed",
            target_type="project",
            target_id=ctx.slug,
            detail={"ttl_hours": 24},
        )
    return EnrollmentOut(code=code, expires_at=expires_at.isoformat())


@router.post("/{slug}/agent-sessions/{session_id}/revoke", response_model=RevokeOut)
def revoke_session(
    session_id: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> RevokeOut:
    try:
        session_uuid = uuid.UUID(session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=NOT_FOUND) from exc
    engine = runtime_engine(request)
    with engine.begin() as conn:
        # The session must belong to this project. Another project's session gets the same 404 as an unknown one.
        in_project = conn.execute(
            select(agent_sessions.c.id).where(
                agent_sessions.c.id == session_uuid, agent_sessions.c.project_id == ctx.project_id
            )
        ).first()
        if in_project is None:
            raise HTTPException(status_code=404, detail=NOT_FOUND)
        released = sessions.revoke_session(conn, ctx.project_id, session_uuid, datetime.now(UTC))
        status = conn.execute(select(agent_sessions.c.status).where(agent_sessions.c.id == session_uuid)).scalar_one()
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="agent_session.revoked",
            outcome="allowed",
            target_type="agent_session",
            target_id=str(session_uuid),
            detail={"leases_released": released},
        )
    return RevokeOut(session_id=str(session_uuid), status=status, leases_released=released)
