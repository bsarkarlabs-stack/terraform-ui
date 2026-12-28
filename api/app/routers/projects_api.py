"""Persistent project, target and audit endpoints (B.2 and B.3).

Every project route goes through require_project, so unauthorized access is decided in one place.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.identity import Identity, current_identity, runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import audit_events, project_memberships, projects, targets

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


class ProjectOut(BaseModel):
    slug: str
    name: str
    role: str


class TargetOut(BaseModel):
    key: str
    label: str
    environment: str
    region_label: str
    status: str


class AuditOut(BaseModel):
    created_at: str
    actor_id: str
    action: str
    outcome: str
    target_type: str | None
    target_id: str | None
    detail: dict[str, Any]


@router.get("", response_model=list[ProjectOut])
def list_projects(request: Request, identity: Identity = Depends(current_identity)) -> list[ProjectOut]:
    """Only the projects the caller is a member of. Other projects are not listed."""
    engine = runtime_engine(request)
    with engine.connect() as conn:
        rows = conn.execute(
            select(projects.c.slug, projects.c.name, project_memberships.c.role)
            .join(project_memberships, project_memberships.c.project_id == projects.c.id)
            .where(project_memberships.c.user_id == identity.user_id, projects.c.status == "active")
            .order_by(projects.c.slug)
        ).all()
    return [ProjectOut(slug=row.slug, name=row.name, role=row.role) for row in rows]


@router.get("/{slug}", response_model=ProjectOut)
def get_project(
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> ProjectOut:
    engine = runtime_engine(request)
    with engine.connect() as conn:
        row = conn.execute(select(projects.c.name).where(projects.c.id == ctx.project_id)).one()
    return ProjectOut(slug=ctx.slug, name=row.name, role=ctx.role)


@router.get("/{slug}/targets", response_model=list[TargetOut])
def list_targets(
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[TargetOut]:
    engine = runtime_engine(request)
    with engine.connect() as conn:
        rows = conn.execute(
            select(targets.c.key, targets.c.label, targets.c.environment, targets.c.region_label, targets.c.status)
            .where(targets.c.project_id == ctx.project_id)
            .order_by(targets.c.key)
        ).all()
    return [
        TargetOut(
            key=row.key,
            label=row.label,
            environment=row.environment,
            region_label=row.region_label,
            status=row.status,
        )
        for row in rows
    ]


@router.get("/{slug}/audit", response_model=list[AuditOut])
def list_audit(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    ctx: ProjectContext = Depends(require_project("read_audit")),
) -> list[AuditOut]:
    """Audit history for the project. Readable by auditors and admins only (owner decision)."""
    engine = runtime_engine(request)
    with engine.connect() as conn:
        rows = conn.execute(
            select(
                audit_events.c.created_at,
                audit_events.c.actor_id,
                audit_events.c.action,
                audit_events.c.outcome,
                audit_events.c.target_type,
                audit_events.c.target_id,
                audit_events.c.detail,
            )
            .where(audit_events.c.project_id == ctx.project_id)
            .order_by(audit_events.c.id.desc())
            .limit(limit)
        ).all()
    return [
        AuditOut(
            created_at=row.created_at.isoformat(),
            actor_id=row.actor_id,
            action=row.action,
            outcome=row.outcome,
            target_type=row.target_type,
            target_id=row.target_id,
            detail=dict(row.detail),
        )
        for row in rows
    ]
