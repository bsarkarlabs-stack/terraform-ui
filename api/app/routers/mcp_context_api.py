"""Read-only Cursor-side view of one request for the dashboard request page (E02, dashboard side).

Route: GET /api/v1/projects/{slug}/requests/{code}/cursor-context

Shows what the Cursor origin and the agent did on this request: origin, the creating agent, the holder of the lease,
the stack directory the agent may change, the latest code revision (file names and base only, never the patch), the
validation status and the last progress lines. It never returns a lease token, a session credential, a configuration
value or a patch.

Access is the same as the request detail and diff routes: require_project("read") and the hidden-target rule (404 for an
unknown, inactive or restricted target). The data comes from the same tables the MCP tools read, so the dashboard and
Cursor see the same request, holder, stack and revision.

Not mounted by this file. Mounting it in app.main and a feature flag are decided by the Laptop 1 lead (D-035).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.db.schema import agents, code_revisions, platform_events, requests, stacks
from app.services.requests_db import get_request

router = APIRouter(prefix="/api/v1/projects/{slug}/requests", tags=["requests", "cursor"])

PROGRESS_LINES = 20


class CursorProgressOut(BaseModel):
    message: str
    percent: int | None
    agent: str
    at: str


class CursorContextOut(BaseModel):
    code: str
    origin: str
    state: str
    target_key: str
    created_by_agent: str | None  # set only for origin cursor
    lease_holder: str | None  # agent name only, never the lease token
    stack_directory: str | None
    revision_sequence: int | None
    base_ref: str | None
    changed_files: list[str]
    validation_status: str | None
    progress: list[CursorProgressOut]


@router.get("/{code}/cursor-context", response_model=CursorContextOut)
def cursor_context(
    request: Request,
    code: str,
    ctx: ProjectContext = Depends(require_project("read")),
) -> dict[str, Any]:
    engine = runtime_engine(request)
    with engine.connect() as conn:
        detail = get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))  # 404 when hidden
        row = conn.execute(
            select(
                requests.c.id,
                requests.c.stack_id,
                requests.c.created_by_agent_id,
                stacks.c.source_dir,
            )
            .select_from(requests.outerjoin(stacks, stacks.c.id == requests.c.stack_id))
            .where(requests.c.code == code, requests.c.project_id == ctx.project_id)
        ).one()
        creator = None
        if row.created_by_agent_id is not None:
            creator = conn.execute(
                select(agents.c.name).where(
                    agents.c.id == row.created_by_agent_id, agents.c.project_id == ctx.project_id
                )
            ).scalar_one_or_none()
        revision = conn.execute(
            select(
                code_revisions.c.sequence,
                code_revisions.c.base_ref,
                code_revisions.c.changed_files,
                code_revisions.c.validation_status,
            )
            .where(code_revisions.c.request_id == row.id)
            .order_by(code_revisions.c.sequence.desc())
            .limit(1)
        ).first()
        progress_rows = conn.execute(
            select(platform_events.c.payload, platform_events.c.actor_id, platform_events.c.created_at)
            .where(platform_events.c.request_id == row.id, platform_events.c.event_type == "request.progress")
            .order_by(platform_events.c.id.desc())
            .limit(PROGRESS_LINES)
        ).all()
    return {
        "code": detail["code"],
        "origin": detail["origin"],
        "state": detail["state"],
        "target_key": detail["target_key"],
        "created_by_agent": creator if detail["origin"] == "cursor" else None,
        "lease_holder": detail.get("lease_holder"),
        "stack_directory": row.source_dir,
        "revision_sequence": None if revision is None else revision.sequence,
        "base_ref": None if revision is None else revision.base_ref,
        "changed_files": [] if revision is None else list(revision.changed_files),
        "validation_status": None if revision is None else revision.validation_status,
        "progress": [
            {
                "message": str(item.payload.get("message", ""))[:200],
                "percent": item.payload.get("percent"),
                "agent": item.actor_id,
                "at": item.created_at.isoformat(),
            }
            for item in progress_rows
        ],
    }
