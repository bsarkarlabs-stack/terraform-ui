"""Read-only agent status and connection endpoints (B.3). Project-scoped through require_project("read").

Connections show references only: an AWS account label and its connection status, and a repository reference
(owner/name). No account IDs, ARNs or credential values are returned.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import Connection, and_, func, not_, select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.config import AppSettings
from app.db.schema import (
    agent_sessions,
    agents,
    aws_accounts,
    job_attempts,
    leases,
    repository_connections,
    requests,
)

router = APIRouter(prefix="/api/v1/projects/{slug}", tags=["platform"])

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


class AgentOut(BaseModel):
    name: str
    execution_mode: str
    session_status: str  # the stored status: active, lost or closed (unchanged)
    last_heartbeat_at: str
    heartbeat_fresh: bool
    session_id: str  # the session's id (not a credential)
    status_label: str  # connected, busy, background_not_configured, disconnected or ended (see _status_label)
    source: str  # dashboard, cursor_manual or simulated_agent: set at registration, never from the name (A9, C9-4)
    busy: bool  # the session holds an unreleased, unexpired lease
    active_request_code: str | None  # null when idle, or when the request's target is hidden from the caller
    last_attempt_failed: bool  # the session's most recent job attempt ended with status failed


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


def _status_label(
    session_status: str, fresh: bool, *, lease_active: bool = False, execution_mode: str = "manual_ide"
) -> str:
    """The execution status of one session (E.20-1). The first rule that matches wins:

    1. background_not_configured: a background-mode session. Nothing can run it (6.3, 17.9), whatever its row says.
    2. ended: a closed session.
    3. disconnected: a lost session, or a heartbeat older than the timeout. This wins over an active lease: session
       and lease are renewed together (17.5), so a lease left by a silent agent only waits to expire.
    4. busy: a live session that holds an active lease.
    5. connected: a live session with no lease. A failed last attempt is reported in last_attempt_failed, not here."""
    if execution_mode == "background_agent":
        return "background_not_configured"
    if session_status == "closed":
        return "ended"
    if session_status != "active" or not fresh:
        return "disconnected"
    return "busy" if lease_active else "connected"


def _session_work(
    conn: Connection, ctx: ProjectContext, session_ids: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, str | None], set[uuid.UUID]]:
    """For these sessions: the busy ones with the request code the caller may see, and the ones whose most recent
    job attempt failed. Lease tokens are never read."""
    visible = visible_target_ids(conn, ctx, "read")
    busy: dict[uuid.UUID, str | None] = {}
    for row in conn.execute(
        select(leases.c.agent_session_id, requests.c.code, requests.c.target_id)
        .select_from(leases.join(requests, requests.c.id == leases.c.request_id))
        .where(
            leases.c.agent_session_id.in_(session_ids),
            leases.c.released_at.is_(None),
            leases.c.expires_at > func.now(),
            requests.c.project_id == ctx.project_id,
        )
        .order_by(leases.c.expires_at)
    ):
        busy[row.agent_session_id] = row.code if visible is None or row.target_id in visible else None
    latest = conn.execute(
        select(job_attempts.c.agent_session_id, job_attempts.c.status)
        .where(job_attempts.c.agent_session_id.in_(session_ids), job_attempts.c.project_id == ctx.project_id)
        .distinct(job_attempts.c.agent_session_id)
        .order_by(job_attempts.c.agent_session_id, job_attempts.c.started_at.desc(), job_attempts.c.attempt_no.desc())
    )
    return busy, {row.agent_session_id for row in latest if row.status == "failed"}


def _session_page(
    request: Request,
    response: Response,
    ctx: ProjectContext,
    *,
    active: bool,
    page: int,
    page_size: int,
) -> list[dict[str, Any]]:
    """One page of agent sessions of the project. active=True: the live sessions. active=False: the history of
    disconnected and ended sessions. Each row is one session (as before). Nothing is deleted or changed here.
    X-Total-Count gives the total for the same filter, so a client can page through it."""
    settings: AppSettings = request.app.state.app_settings
    cutoff = datetime.now(UTC) - settings.heartbeat_timeout
    is_active = and_(agent_sessions.c.status == "active", agent_sessions.c.last_heartbeat_at >= cutoff)
    condition = and_(agents.c.project_id == ctx.project_id, is_active if active else not_(is_active))
    joined = agent_sessions.join(agents, agents.c.id == agent_sessions.c.agent_id)
    with runtime_engine(request).connect() as conn:
        total = conn.execute(select(func.count()).select_from(joined).where(condition)).scalar_one()
        rows = conn.execute(
            select(
                agents.c.name,
                agent_sessions.c.id.label("session_id"),
                agent_sessions.c.execution_mode,
                agent_sessions.c.source,
                agent_sessions.c.status.label("session_status"),
                agent_sessions.c.last_heartbeat_at,
            )
            .select_from(joined)
            .where(condition)
            .order_by(agent_sessions.c.last_heartbeat_at.desc(), agents.c.name, agent_sessions.c.id)
            .limit(page_size)
            .offset((page - 1) * page_size)
        ).all()
        busy, failed = _session_work(conn, ctx, [row.session_id for row in rows])
    response.headers["X-Total-Count"] = str(total)
    out: list[dict[str, Any]] = []
    for row in rows:
        fresh = row.last_heartbeat_at >= cutoff
        out.append(
            {
                "name": row.name,
                "session_id": str(row.session_id),
                "execution_mode": row.execution_mode,
                "source": row.source,
                "session_status": row.session_status,
                "status_label": _status_label(
                    row.session_status,
                    fresh,
                    lease_active=row.session_id in busy,
                    execution_mode=row.execution_mode,
                ),
                "last_heartbeat_at": row.last_heartbeat_at.isoformat(),
                "heartbeat_fresh": bool(fresh),
                "busy": row.session_id in busy,
                "active_request_code": busy.get(row.session_id),
                "last_attempt_failed": row.session_id in failed,
            }
        )
    return out


@router.get("/agents", response_model=list[AgentOut])
def list_agents(
    request: Request,
    response: Response,
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[dict[str, Any]]:
    """The live agent sessions (active, heartbeat fresh), newest heartbeat first. Paged: page and page_size, 25 by
    default, at most 100. Disconnected and ended sessions are on /agents/history."""
    return _session_page(request, response, ctx, active=True, page=page, page_size=page_size)


@router.get("/agents/history", response_model=list[AgentOut])
def list_agent_history(
    request: Request,
    response: Response,
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[dict[str, Any]]:
    """Disconnected and ended agent sessions, newest heartbeat first. Kept for the record; paged like /agents."""
    return _session_page(request, response, ctx, active=False, page=page, page_size=page_size)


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
                repository_connections.c.source_name,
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
            {
                "label": r.label,
                "repo_ref": r.repo_ref,
                "default_branch": r.default_branch,
                "status": r.status,
                "source_name": r.source_name,
            }
            for r in repos
        ],
    }
