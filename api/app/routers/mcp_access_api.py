"""Per-project MCP access (migration 0031): status and the on/off switch for a project admin.

- GET  /api/v1/projects/{slug}/mcp-access   status: enabled, registered agents, unused enrollment codes (count only).
- PUT  /api/v1/projects/{slug}/mcp-access   turn MCP access on or off. Audited in the same transaction.

Only a project admin (manage_project) can read or change it. A denial is audited by require_project. The
switch is off for every new project. Codes and session credentials are never returned here.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, update

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import agent_enrollments, agent_sessions, agents, projects
from app.services.audit import record

router = APIRouter(prefix="/api/v1/projects", tags=["mcp-access"])


class AgentStatusOut(BaseModel):
    agent_name: str
    status: str
    last_heartbeat_at: datetime
    expires_at: datetime
    revoked_at: datetime | None


class McpAccessOut(BaseModel):
    slug: str
    enabled: bool
    agents: list[AgentStatusOut]
    unused_enrollment_codes: int


class McpAccessIn(BaseModel):
    # Unknown fields are refused. The body is only the switch.
    model_config = ConfigDict(extra="forbid")
    enabled: bool


def _enabled(conn, project_id) -> bool:  # type: ignore[no-untyped-def]
    row = conn.execute(select(projects.c.mcp_enabled).where(projects.c.id == project_id)).one()
    return bool(row.mcp_enabled)


@router.get("/{slug}/mcp-access", response_model=McpAccessOut)
def get_mcp_access(
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> McpAccessOut:
    engine = runtime_engine(request)
    now = datetime.now(UTC)
    with engine.connect() as conn:
        enabled = _enabled(conn, ctx.project_id)
        rows = conn.execute(
            select(
                agents.c.name,
                agent_sessions.c.status,
                agent_sessions.c.last_heartbeat_at,
                agent_sessions.c.expires_at,
                agent_sessions.c.revoked_at,
            )
            .select_from(agent_sessions.join(agents, agents.c.id == agent_sessions.c.agent_id))
            .where(agent_sessions.c.project_id == ctx.project_id)
            .order_by(agent_sessions.c.last_heartbeat_at.desc())
            .limit(50)
        ).all()
        unused = conn.execute(
            select(func.count())
            .select_from(agent_enrollments)
            .where(
                agent_enrollments.c.project_id == ctx.project_id,
                agent_enrollments.c.used_at.is_(None),
                agent_enrollments.c.expires_at > now,
            )
        ).scalar_one()
    return McpAccessOut(
        slug=ctx.slug,
        enabled=enabled,
        agents=[
            AgentStatusOut(
                agent_name=str(r.name),
                status=str(r.status),
                last_heartbeat_at=r.last_heartbeat_at,
                expires_at=r.expires_at,
                revoked_at=r.revoked_at,
            )
            for r in rows
        ],
        unused_enrollment_codes=int(unused),
    )


@router.put("/{slug}/mcp-access", response_model=McpAccessOut)
def set_mcp_access(
    body: McpAccessIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> McpAccessOut:
    engine = runtime_engine(request)
    with engine.begin() as conn:
        conn.execute(
            update(projects)
            .where(projects.c.id == ctx.project_id)
            .values(mcp_enabled=body.enabled, updated_at=func.now())
        )
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="project.mcp_access",
            outcome="allowed",
            target_type="project",
            target_id=ctx.slug,
            detail={"enabled": body.enabled},
        )
    return get_mcp_access(request, ctx)
