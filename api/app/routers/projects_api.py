"""Persistent project, target and audit endpoints (B.2 and B.3).

Every project route goes through require_project, so unauthorized access is decided in one place.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.identity import Identity, current_identity, runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.db.schema import audit_events, project_memberships, projects, stacks, targets
from app.domain.environment_types import environment_type

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


class ProjectOut(BaseModel):
    slug: str
    name: str
    role: str
    description: str = ""
    policy_label: str = "standard"


class TargetOut(BaseModel):
    key: str
    label: str
    environment: str  # the type: dev, qa, staging, uat, production or custom (legacy other reads as custom)
    environment_name: str = ""  # the customer-defined name
    region_label: str
    status: str


class StackOut(BaseModel):
    target_key: str
    source_dir: str
    state_key_ref: str | None
    status: str
    depends_on: str | None = None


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
            select(
                projects.c.slug,
                projects.c.name,
                projects.c.description,
                projects.c.policy_label,
                project_memberships.c.role,
            )
            .join(project_memberships, project_memberships.c.project_id == projects.c.id)
            .where(project_memberships.c.user_id == identity.user_id, projects.c.status == "active")
            .order_by(projects.c.slug)
        ).all()
    return [
        ProjectOut(
            slug=row.slug,
            name=row.name,
            role=row.role,
            description=row.description,
            policy_label=row.policy_label,
        )
        for row in rows
    ]


@router.get("/{slug}", response_model=ProjectOut)
def get_project(
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> ProjectOut:
    engine = runtime_engine(request)
    with engine.connect() as conn:
        row = conn.execute(
            select(projects.c.name, projects.c.description, projects.c.policy_label).where(
                projects.c.id == ctx.project_id
            )
        ).one()
    return ProjectOut(
        slug=ctx.slug,
        name=row.name,
        role=ctx.role,
        description=row.description,
        policy_label=row.policy_label,
    )


@router.get("/{slug}/targets", response_model=list[TargetOut])
def list_targets(
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[TargetOut]:
    """Only the targets the caller may read (B.2). A restricted target the caller is not on is not listed, the same
    way the single-target and stack routes answer 404 for it."""
    engine = runtime_engine(request)
    with engine.connect() as conn:
        visible = visible_target_ids(conn, ctx, "read")
        rows = conn.execute(
            select(
                targets.c.id,
                targets.c.key,
                targets.c.label,
                targets.c.environment,
                targets.c.environment_name,
                targets.c.region_label,
                targets.c.status,
            )
            .where(targets.c.project_id == ctx.project_id)
            .order_by(targets.c.key)
        ).all()
    return [
        TargetOut(
            key=row.key,
            label=row.label,
            environment=environment_type(row.environment),
            environment_name=row.environment_name or row.key,
            region_label=row.region_label,
            status=row.status,
        )
        for row in rows
        if visible is None or row.id in visible
    ]


@router.get("/{slug}/stacks", response_model=list[StackOut])
def list_stacks(
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[StackOut]:
    """Read-only stack list for project members (D-031). Limited to this project. Stacks on a restricted target
    the caller cannot read are omitted, the same way GET /targets hides that target."""
    engine = runtime_engine(request)
    with engine.connect() as conn:
        visible = visible_target_ids(conn, ctx, "read")
        from app.db.extensions import stack_dependencies

        rows = conn.execute(
            select(
                stacks.c.target_id,
                targets.c.key,
                stacks.c.source_dir,
                stacks.c.state_key_ref,
                stacks.c.status,
                stack_dependencies.c.depends_on_ref,
            )
            .join(targets, targets.c.id == stacks.c.target_id)
            .outerjoin(
                stack_dependencies,
                (stack_dependencies.c.stack_id == stacks.c.id)
                & (stack_dependencies.c.project_id == stacks.c.project_id),
            )
            .where(stacks.c.project_id == ctx.project_id, targets.c.project_id == ctx.project_id)
            .order_by(targets.c.key, stacks.c.source_dir)
        ).all()
    return [
        StackOut(
            target_key=row.key,
            source_dir=row.source_dir,
            state_key_ref=row.state_key_ref,
            status=row.status,
            depends_on=row.depends_on_ref,
        )
        for row in rows
        if visible is None or row.target_id in visible
    ]


@router.get("/{slug}/audit", response_model=list[AuditOut])
def list_audit(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100000),
    action: str | None = Query(default=None, max_length=64),
    outcome: str | None = Query(default=None, max_length=16),
    request_code: str | None = Query(default=None, max_length=32),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    ctx: ProjectContext = Depends(require_project("read_audit")),
) -> list[AuditOut]:
    """Audit history for the project, newest first, with filters (C7-3). Readable by auditors and admins only."""
    engine = runtime_engine(request)
    query = (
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
        .offset(offset)
        .limit(limit)
    )
    if action is not None:
        query = query.where(audit_events.c.action == action)
    if outcome is not None:
        query = query.where(audit_events.c.outcome == outcome)
    if request_code is not None:
        query = query.where(audit_events.c.target_type == "request", audit_events.c.target_id == request_code)
    if since is not None:
        query = query.where(audit_events.c.created_at >= since)
    if until is not None:
        query = query.where(audit_events.c.created_at <= until)
    with engine.connect() as conn:
        rows = conn.execute(query).all()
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
