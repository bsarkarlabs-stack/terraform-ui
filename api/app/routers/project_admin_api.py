"""Project creation, project settings, membership and connection references (Stage C, C.2, C.3, C.7).

Permission rules, all enforced here in FastAPI (the UI only hides buttons):
- Create a project: platform admin only (users.platform_admin). The creator becomes the project's first admin.
- Edit project settings, manage members and add connection references: project admin of that project only.
- A project admin can give only the project roles in ROLES. Platform admin is not a project role and cannot be given.
- Nobody changes their own membership (no self-role escalation or self-removal).
- Membership changes stay inside the project named in the path. The body cannot name another project.
- The last project administrator cannot be removed or demoted. The project row is locked while a change is made,
  so two admins cannot each remove the other at the same time.
- Every change is audited in the same transaction. Denials are audited before the 403 is returned.
- Connection fields are references only. A 12-digit account ID, an ARN, or anything that looks like a secret is refused.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import Connection, Row, func, select, update
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity, current_identity, runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import aws_accounts, project_memberships, projects, repository_connections, users
from app.discovery.config import ConnectionDetailError, check_default_branch, check_repo_ref, has_account_id
from app.domain.secret_check import contains_secret
from app.routers.projects_api import ProjectOut
from app.services.audit import record

router = APIRouter(prefix="/api/v1/projects", tags=["project-admin"])

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")
LOGIN_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
POLICY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
BRANCH_PATTERN = re.compile(r"^[A-Za-z0-9._/-]{1,120}$")
PROJECT_ROLES = Literal["viewer", "requester", "approver", "auditor", "admin"]


class _Strict(BaseModel):
    # Unknown fields are refused, so a request cannot smuggle in platform_admin or another project.
    model_config = ConfigDict(extra="forbid")


class ProjectCreateIn(_Strict):
    slug: str = Field(pattern=SLUG_PATTERN.pattern)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)


class ProjectUpdateIn(_Strict):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    policy_label: str | None = Field(default=None, pattern=POLICY_PATTERN.pattern)


class MemberOut(BaseModel):
    login: str
    display_name: str
    role: str


class MemberAddIn(_Strict):
    login: str = Field(pattern=LOGIN_PATTERN.pattern)
    role: PROJECT_ROLES


class MemberRoleIn(_Strict):
    role: PROJECT_ROLES


class AwsAccountIn(_Strict):
    label: str = Field(min_length=1, max_length=120)
    environment: Literal["uat", "staging", "production", "other"]
    account_ref: str = Field(min_length=1, max_length=120)
    read_role_ref: str | None = Field(default=None, max_length=120)


class RepositoryIn(_Strict):
    label: str = Field(min_length=1, max_length=120)
    repo_ref: str = Field(min_length=3, max_length=201)
    default_branch: str = Field(default="main", pattern=BRANCH_PATTERN.pattern)


class ReferenceOut(BaseModel):
    label: str
    status: str


def _refuse_secret(value: str, field: str) -> None:
    if contains_secret(value):
        raise HTTPException(status_code=400, detail={"field": field, "reason": "Value looks like a secret."})


def _refuse_reference(value: str, field: str) -> None:
    """References only: no 12-digit account ID anywhere (D1-1), no ARNs, nothing that looks like a secret."""
    if has_account_id(value) or "arn:" in value.lower():
        raise HTTPException(
            status_code=400, detail={"field": field, "reason": "Use a reference name, not an ID or ARN."}
        )
    _refuse_secret(value, field)


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(
    request: Request,
    raw: Any = Body(...),
    identity: Identity = Depends(current_identity),
) -> ProjectOut:
    # The body is validated only after the permission check, so a caller without platform rights gets 403 and an
    # audit row whatever the body contains (a schema error would otherwise answer 400 with no audit).
    engine = runtime_engine(request)
    if not identity.platform_admin:
        raw_slug = raw.get("slug") if isinstance(raw, dict) else None
        with engine.begin() as conn:
            record(
                conn,
                project_id=None,
                actor_type="user",
                actor_id=identity.login,
                action="access.denied",
                outcome="denied",
                target_type="project",
                target_id=raw_slug if isinstance(raw_slug, str) else None,
                detail={"permission": "create_project"},
            )
        raise HTTPException(status_code=403, detail="not allowed for your role")
    try:
        body = ProjectCreateIn.model_validate(raw)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc
    _refuse_secret(body.name, "name")
    _refuse_secret(body.description, "description")
    try:
        with engine.begin() as conn:
            project_id = conn.execute(
                projects.insert()
                .values(slug=body.slug, name=body.name, description=body.description)
                .returning(projects.c.id)
            ).scalar_one()
            conn.execute(
                project_memberships.insert().values(
                    project_id=project_id,
                    user_id=identity.user_id,
                    role="admin",
                )
            )
            record(
                conn,
                project_id=project_id,
                actor_type="user",
                actor_id=identity.login,
                action="project.create",
                outcome="allowed",
                target_type="project",
                target_id=body.slug,
                detail={"creator_role": "admin"},
            )
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A project with this slug already exists.") from exc
    return ProjectOut(
        slug=body.slug, name=body.name, role="admin", description=body.description, policy_label="standard"
    )


@router.patch("/{slug}", response_model=ProjectOut)
def update_project(
    body: ProjectUpdateIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> ProjectOut:
    engine = runtime_engine(request)
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No settings to change.")
    for field in ("name", "description"):
        if field in changes:
            _refuse_secret(changes[field], field)
    with engine.begin() as conn:
        conn.execute(update(projects).where(projects.c.id == ctx.project_id).values(**changes, updated_at=func.now()))
        row = conn.execute(
            select(projects.c.name, projects.c.description, projects.c.policy_label).where(
                projects.c.id == ctx.project_id
            )
        ).one()
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="project.update",
            outcome="allowed",
            target_type="project",
            target_id=ctx.slug,
            detail={"fields": sorted(changes)},
        )
    return ProjectOut(
        slug=ctx.slug,
        name=row.name,
        role=ctx.role,
        description=row.description,
        policy_label=row.policy_label,
    )


@router.get("/{slug}/members", response_model=list[MemberOut])
def list_members(
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[MemberOut]:
    engine = runtime_engine(request)
    with engine.connect() as conn:
        rows = conn.execute(
            select(users.c.login, users.c.display_name, project_memberships.c.role)
            .join(project_memberships, project_memberships.c.user_id == users.c.id)
            .where(project_memberships.c.project_id == ctx.project_id)
            .order_by(users.c.login)
        ).all()
    return [MemberOut(login=row.login, display_name=row.display_name, role=row.role) for row in rows]


def _lock_project(conn: Connection, project_id: uuid.UUID) -> None:
    """Serialize membership changes for one project (last-admin check and update happen under this lock)."""
    conn.execute(select(projects.c.id).where(projects.c.id == project_id).with_for_update())


def _admin_count(conn: Connection, project_id: uuid.UUID) -> int:
    return int(
        conn.execute(
            select(func.count())
            .select_from(project_memberships)
            .where(project_memberships.c.project_id == project_id, project_memberships.c.role == "admin")
        ).scalar_one()
    )


def _membership(conn: Connection, project_id: uuid.UUID, login: str) -> Row[Any] | None:
    return conn.execute(
        select(project_memberships.c.id, project_memberships.c.role, project_memberships.c.user_id)
        .join(users, users.c.id == project_memberships.c.user_id)
        .where(project_memberships.c.project_id == project_id, users.c.login == login)
    ).first()


@router.post("/{slug}/members", response_model=MemberOut, status_code=201)
def add_member(
    body: MemberAddIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> MemberOut:
    engine = runtime_engine(request)
    if body.login == ctx.identity.login:
        _self_refused(engine, ctx)
    with engine.begin() as conn:
        _lock_project(conn, ctx.project_id)
        user = conn.execute(
            select(users.c.id, users.c.login, users.c.display_name, users.c.status).where(users.c.login == body.login)
        ).first()
        if user is None or user.status != "active":
            raise HTTPException(status_code=400, detail={"field": "login", "reason": "No active user has this login."})
        current = _membership(conn, ctx.project_id, body.login)
        if (
            current is not None
            and current.role == "admin"
            and body.role != "admin"
            and _admin_count(conn, ctx.project_id) <= 1
        ):
            raise HTTPException(status_code=409, detail="The last project administrator cannot be removed or demoted.")
        if current is None:
            conn.execute(
                project_memberships.insert().values(project_id=ctx.project_id, user_id=user.id, role=body.role)
            )
            action = "member.add"
        else:
            conn.execute(
                update(project_memberships).where(project_memberships.c.id == current.id).values(role=body.role)
            )
            action = "member.role_change"
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action=action,
            outcome="allowed",
            target_type="membership",
            target_id=body.login,
            detail={"role": body.role, "previous_role": current.role if current is not None else None},
        )
    return MemberOut(login=user.login, display_name=user.display_name, role=body.role)


def _self_refused(engine, ctx: ProjectContext) -> None:  # type: ignore[no-untyped-def]
    with engine.begin() as conn:
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="access.denied",
            outcome="denied",
            target_type="membership",
            target_id=ctx.slug,
            detail={"reason": "self_change"},
        )
    raise HTTPException(status_code=403, detail="You cannot change your own membership.")


@router.patch("/{slug}/members/{login}", response_model=MemberOut)
def change_role(
    login: str,
    body: MemberRoleIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> MemberOut:
    engine = runtime_engine(request)
    if login == ctx.identity.login:
        _self_refused(engine, ctx)
    with engine.begin() as conn:
        _lock_project(conn, ctx.project_id)
        current = _membership(conn, ctx.project_id, login)
        if current is None:
            raise HTTPException(status_code=404, detail="not found")
        if current.role == "admin" and body.role != "admin" and _admin_count(conn, ctx.project_id) <= 1:
            raise HTTPException(status_code=409, detail="The last project administrator cannot be removed or demoted.")
        conn.execute(update(project_memberships).where(project_memberships.c.id == current.id).values(role=body.role))
        user = conn.execute(select(users.c.display_name).where(users.c.id == current.user_id)).one()
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="member.role_change",
            outcome="allowed",
            target_type="membership",
            target_id=login,
            detail={"role": body.role, "previous_role": current.role},
        )
    return MemberOut(login=login, display_name=user.display_name, role=body.role)


@router.delete("/{slug}/members/{login}", status_code=204)
def remove_member(
    login: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> None:
    engine = runtime_engine(request)
    if login == ctx.identity.login:
        _self_refused(engine, ctx)
    with engine.begin() as conn:
        _lock_project(conn, ctx.project_id)
        current = _membership(conn, ctx.project_id, login)
        if current is None:
            raise HTTPException(status_code=404, detail="not found")
        if current.role == "admin" and _admin_count(conn, ctx.project_id) <= 1:
            raise HTTPException(status_code=409, detail="The last project administrator cannot be removed or demoted.")
        conn.execute(project_memberships.delete().where(project_memberships.c.id == current.id))
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="member.remove",
            outcome="allowed",
            target_type="membership",
            target_id=login,
            detail={"previous_role": current.role},
        )


@router.post("/{slug}/aws-accounts", response_model=ReferenceOut, status_code=201)
def add_aws_account(
    body: AwsAccountIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> ReferenceOut:
    engine = runtime_engine(request)
    _refuse_reference(body.label, "label")
    _refuse_reference(body.account_ref, "account_ref")
    if body.read_role_ref is not None:
        _refuse_reference(body.read_role_ref, "read_role_ref")
    try:
        with engine.begin() as conn:
            conn.execute(
                aws_accounts.insert().values(
                    project_id=ctx.project_id,
                    label=body.label,
                    environment=body.environment,
                    account_ref=body.account_ref,
                    read_role_ref=body.read_role_ref,
                    connection_status="unverified",
                    status="active",
                )
            )
            record(
                conn,
                project_id=ctx.project_id,
                actor_type="user",
                actor_id=ctx.identity.login,
                action="aws_account.add",
                outcome="allowed",
                target_type="aws_account",
                target_id=body.label,
                detail={"environment": body.environment},
            )
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="An account with this label already exists.") from exc
    return ReferenceOut(label=body.label, status="unverified")


@router.post("/{slug}/repositories", response_model=ReferenceOut, status_code=201)
def add_repository(
    body: RepositoryIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> ReferenceOut:
    engine = runtime_engine(request)
    _refuse_reference(body.label, "label")
    try:
        check_repo_ref(body.repo_ref)
        check_default_branch(body.default_branch)
    except ConnectionDetailError as exc:
        raise HTTPException(status_code=400, detail={"field": exc.field, "reason": exc.reason}) from exc
    _refuse_reference(body.repo_ref, "repo_ref")
    try:
        with engine.begin() as conn:
            conn.execute(
                repository_connections.insert().values(
                    project_id=ctx.project_id,
                    label=body.label,
                    provider="github",
                    repo_ref=body.repo_ref,
                    default_branch=body.default_branch,
                    credential_ref=None,
                    status="unverified",
                )
            )
            record(
                conn,
                project_id=ctx.project_id,
                actor_type="user",
                actor_id=ctx.identity.login,
                action="repository.add",
                outcome="allowed",
                target_type="repository",
                target_id=body.label,
                detail={"default_branch": body.default_branch},
            )
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A repository with this label already exists.") from exc
    return ReferenceOut(label=body.label, status="unverified")
