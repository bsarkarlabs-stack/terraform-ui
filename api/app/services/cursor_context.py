"""Read-only stack context for a Cursor agent (E.4).

E4-1 `project_stack_context`: the targets of one project with their stacks (source directory and branch) and the
repository reference that Stage D's source discovery verified. E4-2 `request_stack`: the stack directory of one request
the caller has claimed; the agent may change only files under that directory.

Rules:
- Only the project the caller is scoped to. The MCP layer checks the scope before it calls these functions.
- Restricted targets (those with target memberships) are not open to agents, so they and their stacks are left out.
- Only active targets and stacks are listed. A repository reference is returned only for an active repository
  connection, the same rule that inventory uses for a verified repository.
- No state contents, no state key or credential reference, no account reference, no ARN, no region. The output is
  built from an allowlist of columns, and every read leaves an mcp.read audit row.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Connection, Engine, and_, select

from app.db.schema import projects, repository_connections, requests, stacks, target_memberships, targets
from app.services.audit import record as audit_record


class ContextNotFound(LookupError):
    """Unknown project or request, a restricted target, or a project that is not active. One message for all of them."""


def _restricted_target_ids(conn: Connection, project_id: uuid.UUID) -> set[uuid.UUID]:
    rows = conn.execute(select(target_memberships.c.target_id).where(target_memberships.c.project_id == project_id))
    return {row.target_id for row in rows.all()}


def project_stack_context(engine: Engine, project_slug: str) -> dict[str, Any]:
    """E4-1: the project's active, unrestricted targets, each with its active stacks."""
    with engine.begin() as conn:
        project = conn.execute(
            select(projects.c.id, projects.c.name).where(projects.c.slug == project_slug, projects.c.status == "active")
        ).first()
        if project is None:
            raise ContextNotFound(project_slug)
        restricted = _restricted_target_ids(conn, project.id)
        target_rows = conn.execute(
            select(targets.c.id, targets.c.key, targets.c.label, targets.c.environment, targets.c.region_label)
            .where(targets.c.project_id == project.id, targets.c.status == "active")
            .order_by(targets.c.key)
        ).all()
        stack_rows = conn.execute(
            select(
                stacks.c.target_id,
                stacks.c.source_dir,
                repository_connections.c.repo_ref,
                repository_connections.c.default_branch,
                repository_connections.c.status.label("repo_status"),
            )
            .select_from(
                stacks.outerjoin(
                    repository_connections,
                    and_(
                        repository_connections.c.id == stacks.c.repository_connection_id,
                        repository_connections.c.project_id == stacks.c.project_id,
                    ),
                )
            )
            .where(stacks.c.project_id == project.id, stacks.c.status == "active")
            .order_by(stacks.c.source_dir)
        ).all()
        audit_record(
            conn,
            project_id=project.id,
            actor_type="agent",
            actor_id="mcp",
            action="mcp.read",
            outcome="allowed",
            target_type="project",
            target_id=project_slug,
            detail={"permission": "read", "count": len(target_rows)},
        )
    by_target: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for stack in stack_rows:
        verified = stack.repo_status == "active"
        by_target.setdefault(stack.target_id, []).append(
            {
                "source_dir": stack.source_dir,
                "branch": stack.default_branch if verified else None,
                "repository_ref": stack.repo_ref if verified else None,
            }
        )
    visible = [row for row in target_rows if row.id not in restricted]
    return {
        "project": project_slug,
        "name": project.name,
        "targets": [
            {
                "key": row.key,
                "label": row.label,
                "environment": row.environment,
                "region_label": row.region_label,
                "stacks": by_target.get(row.id, []),
            }
            for row in visible
        ],
    }


def request_stack(engine: Engine, request_code: str) -> dict[str, Any]:
    """E4-2: the stack directory of one request. The caller checks the claim (lease) before this call."""
    with engine.begin() as conn:
        row = conn.execute(
            select(
                requests.c.project_id,
                requests.c.target_id,
                targets.c.key.label("target_key"),
                stacks.c.source_dir,
            )
            .select_from(
                requests.join(targets, targets.c.id == requests.c.target_id).outerjoin(
                    stacks,
                    and_(stacks.c.id == requests.c.stack_id, stacks.c.project_id == requests.c.project_id),
                )
            )
            .where(requests.c.code == request_code)
        ).first()
        if row is None or row.target_id in _restricted_target_ids(conn, row.project_id):
            raise ContextNotFound(request_code)
        audit_record(
            conn,
            project_id=row.project_id,
            actor_type="agent",
            actor_id="mcp",
            action="mcp.read",
            outcome="allowed",
            target_type="request",
            target_id=request_code,
            detail={"permission": "read", "count": 1},
        )
    return {"request_id": request_code, "target_key": row.target_key, "stack_directory": row.source_dir}
