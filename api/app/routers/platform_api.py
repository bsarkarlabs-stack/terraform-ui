"""Read-only agent status and connection endpoints (B.3). Project-scoped through require_project("read").

Connections show references only: an AWS account label and its connection status, and a repository reference
(owner/name). No account IDs, ARNs or credential values are returned.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.config import AppSettings
from app.db.schema import agent_sessions, agents, aws_accounts, repository_connections

router = APIRouter(prefix="/api/v1/projects/{slug}", tags=["platform"])


class AgentOut(BaseModel):
    name: str
    execution_mode: str
    session_status: str
    last_heartbeat_at: str
    heartbeat_fresh: bool


class AwsAccountOut(BaseModel):
    label: str
    environment: str
    connection_status: str
    status: str


class RepositoryOut(BaseModel):
    label: str
    repo_ref: str
    default_branch: str
    status: str


class ConnectionsOut(BaseModel):
    aws_accounts: list[AwsAccountOut]
    repositories: list[RepositoryOut]


@router.get("/agents", response_model=list[AgentOut])
def list_agents(request: Request, ctx: ProjectContext = Depends(require_project("read"))) -> list[dict[str, Any]]:
    settings: AppSettings = request.app.state.app_settings
    now = datetime.now(UTC)
    with runtime_engine(request).connect() as conn:
        rows = conn.execute(
            select(
                agents.c.name,
                agent_sessions.c.execution_mode,
                agent_sessions.c.status.label("session_status"),
                agent_sessions.c.last_heartbeat_at,
            )
            .join(agent_sessions, agent_sessions.c.agent_id == agents.c.id)
            .where(agents.c.project_id == ctx.project_id)
            .order_by(agents.c.name)
        ).all()
    out: list[dict[str, Any]] = []
    for row in rows:
        fresh = (now - row.last_heartbeat_at) <= settings.heartbeat_timeout
        out.append(
            {
                "name": row.name,
                "execution_mode": row.execution_mode,
                "session_status": row.session_status,
                "last_heartbeat_at": row.last_heartbeat_at.isoformat(),
                "heartbeat_fresh": bool(fresh),
            }
        )
    return out


@router.get("/connections", response_model=ConnectionsOut)
def list_connections(request: Request, ctx: ProjectContext = Depends(require_project("read"))) -> dict[str, Any]:
    with runtime_engine(request).connect() as conn:
        accounts = conn.execute(
            select(
                aws_accounts.c.label,
                aws_accounts.c.environment,
                aws_accounts.c.connection_status,
                aws_accounts.c.status,
            )
            .where(aws_accounts.c.project_id == ctx.project_id)
            .order_by(aws_accounts.c.label)
        ).all()
        repos = conn.execute(
            select(
                repository_connections.c.label,
                repository_connections.c.repo_ref,
                repository_connections.c.default_branch,
                repository_connections.c.status,
            )
            .where(repository_connections.c.project_id == ctx.project_id)
            .order_by(repository_connections.c.label)
        ).all()
    return {
        "aws_accounts": [
            {
                "label": a.label,
                "environment": a.environment,
                "connection_status": a.connection_status,
                "status": a.status,
            }
            for a in accounts
        ],
        "repositories": [
            {"label": r.label, "repo_ref": r.repo_ref, "default_branch": r.default_branch, "status": r.status}
            for r in repos
        ],
    }
