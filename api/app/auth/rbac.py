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
from sqlalchemy import select

from app.auth.identity import Identity, current_identity, runtime_engine
from app.db.schema import project_memberships, projects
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
