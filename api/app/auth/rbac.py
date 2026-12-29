"""Project-level and target-level authorization (B.2).

Rules:
- A caller who is not a member of the project (or the project does not exist) gets 404. The response does
  not reveal whether the project exists. The denial is audited with the requested slug.
- A member whose role lacks the permission gets 403, and the denial is audited.
- Every allowed write is audited by its route in the same transaction (B.8).

Roles and their permissions:
  viewer     read
  requester  read, create_request
  approver   read, create_request, approve (later stage)
  auditor    read, read_audit
  admin      read, create_request, approve, read_audit, manage_project
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy import Connection, select

from app.auth.identity import Identity, current_identity, runtime_engine
from app.db.schema import project_memberships, projects, target_memberships, targets
from app.services.audit import record

PERMISSIONS: dict[str, frozenset[str]] = {
    "read": frozenset({"viewer", "requester", "approver", "auditor", "admin"}),
    "create_request": frozenset({"requester", "approver", "admin"}),
    "read_audit": frozenset({"auditor", "admin"}),
    "manage_project": frozenset({"admin"}),
}


@dataclass(frozen=True)
class ProjectContext:
    project_id: uuid.UUID
    slug: str
    identity: Identity
    role: str


def target_role(
    conn: Connection, project_id: uuid.UUID, target_id: uuid.UUID, user_id: uuid.UUID, project_role: str
) -> str | None:
    """The role that applies to one target for one user (B.2).

    - A project admin always keeps access to every target of the project.
    - A target with no target memberships is open: every project member gets the project role there.
    - A restricted target (it has target memberships) is open only to its members, with their target role.
    """
    if project_role == "admin":
        return project_role
    restricted = conn.execute(
        select(target_memberships.c.id).where(target_memberships.c.target_id == target_id).limit(1)
    ).first()
    if restricted is None:
        return project_role
    return conn.execute(
        select(target_memberships.c.role).where(
            target_memberships.c.target_id == target_id,
            target_memberships.c.user_id == user_id,
            target_memberships.c.project_id == project_id,
        )
    ).scalar_one_or_none()


def target_allowed(
    conn: Connection,
    ctx: ProjectContext,
    target_id: uuid.UUID,
    permission: str,
    target_key: str,
) -> bool:
    """True when the caller may use the target for this permission. A denial is audited and returns False.

    It returns instead of raising, so the caller can commit the audit row first and answer 403 afterwards.
    Raising inside the transaction would roll the denial back."""
    role = target_role(conn, ctx.project_id, target_id, ctx.identity.user_id, ctx.role)
    if role is not None and role in PERMISSIONS[permission]:
        return True
    record(
        conn,
        project_id=ctx.project_id,
        actor_type="user",
        actor_id=ctx.identity.login,
        action="access.denied",
        outcome="denied",
        target_type="target",
        target_id=target_key,
        detail={"permission": permission, "role": role or "none"},
    )
    return False


def visible_target_ids(conn: Connection, ctx: ProjectContext, permission: str) -> set[uuid.UUID] | None:
    """Targets the caller may read. None means all of them (admins). Used to filter list and detail (B.2)."""
    if ctx.role == "admin":
        return None
    project_targets = {
        row.id for row in conn.execute(select(targets.c.id).where(targets.c.project_id == ctx.project_id)).all()
    }
    restricted = {
        row.target_id
        for row in conn.execute(
            select(target_memberships.c.target_id).where(target_memberships.c.project_id == ctx.project_id)
        ).all()
    }
    mine = {
        row.target_id
        for row in conn.execute(
            select(target_memberships.c.target_id, target_memberships.c.role).where(
                target_memberships.c.project_id == ctx.project_id,
                target_memberships.c.user_id == ctx.identity.user_id,
            )
        ).all()
        if row.role in PERMISSIONS[permission]
    }
    return (project_targets - restricted) | mine


def visible_target_keys(conn: Connection, ctx: ProjectContext, permission: str) -> frozenset[str] | None:
    """The keys of the targets the caller may use for this permission. None means all (admins).

    Built on visible_target_ids, so the REST routes and the live event stream apply the same rule."""
    visible = visible_target_ids(conn, ctx, permission)
    if visible is None:
        return None
    rows = conn.execute(select(targets.c.id, targets.c.key).where(targets.c.project_id == ctx.project_id)).all()
    return frozenset(row.key for row in rows if row.id in visible)


def require_project(permission: str) -> Callable[..., ProjectContext]:
    """FastAPI dependency: the project named in the path, the caller's membership and the permission."""
    if permission not in PERMISSIONS:
        raise ValueError(f"unknown permission: {permission}")

    def dependency(
        slug: str,
        request: Request,
        identity: Identity = Depends(current_identity),
    ) -> ProjectContext:
        engine = runtime_engine(request)
        with engine.begin() as conn:
            project_id = conn.execute(
                select(projects.c.id).where(projects.c.slug == slug, projects.c.status == "active")
            ).scalar_one_or_none()
            role: str | None = None
            if project_id is not None:
                role = conn.execute(
                    select(project_memberships.c.role).where(
                        project_memberships.c.project_id == project_id,
                        project_memberships.c.user_id == identity.user_id,
                    )
                ).scalar_one_or_none()
            allowed = role is not None and role in PERMISSIONS[permission]
            if not allowed:
                record(
                    conn,
                    project_id=project_id,
                    actor_type="user",
                    actor_id=identity.login,
                    action="access.denied",
                    outcome="denied",
                    target_type="project",
                    target_id=slug,
                    detail={"permission": permission, "role": role or "none"},
                )
        if project_id is None or role is None:
            raise HTTPException(status_code=404, detail="not found")
        if not allowed:
            raise HTTPException(status_code=403, detail="not allowed for your role")
        return ProjectContext(project_id=project_id, slug=slug, identity=identity, role=role)

    return dependency
