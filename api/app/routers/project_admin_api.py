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
import threading
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import Connection, Row, func, select, update
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity, current_identity, runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.extensions import stack_dependencies
from app.db.schema import (
    aws_accounts,
    project_memberships,
    projects,
    repository_connections,
    stacks,
    targets,
    users,
)
from app.discovery.config import ConnectionDetailError, check_default_branch, check_repo_ref, has_account_id
from app.domain.environment_types import ENVIRONMENT_NAME_MAX, normalise_for_storage
from app.domain.secret_check import contains_secret
from app.integrations.aws_discovery import DiscoveryConfigError, validate_region, validate_role_ref
from app.routers.projects_api import ProjectOut, StackOut, TargetOut
from app.services.audit import record
from app.services.inventory import configured_source_root
from app.services.requests_db import contains_account_id
from app.services.stack_admin import (
    check_depends_on,
    check_source_dir,
    check_state_key_ref,
    check_target_matches_account_environment,
    dependency_creates_cycle,
    require_stack_in_source,
    stack_dirs_in_source,
    stack_ref,
)

router = APIRouter(prefix="/api/v1/projects", tags=["project-admin"])

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")
LOGIN_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
POLICY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
BRANCH_PATTERN = re.compile(r"^[A-Za-z0-9._/-]{1,120}$")
TARGET_KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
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


class TargetIn(_Strict):
    """GAP-1: a target is an AWS account + region + environment. `key` is the target's name, unique per project."""

    key: str = Field(pattern=TARGET_KEY_PATTERN.pattern)
    label: str = Field(min_length=1, max_length=120)
    aws_account_label: str = Field(min_length=1, max_length=120)
    # The environment TYPE. "other" is the legacy value: accepted, and stored as "custom".
    environment: Literal["dev", "qa", "staging", "uat", "production", "custom", "other"]
    # The customer-defined name. Defaults to the key. Several targets may share a type, never a key.
    environment_name: str | None = Field(default=None, min_length=1, max_length=ENVIRONMENT_NAME_MAX)
    region_label: str = Field(min_length=1, max_length=64)
    branch: str = Field(default="main", pattern=BRANCH_PATTERN.pattern)


class StackIn(_Strict):
    """GAP-1: a stack is a root folder of the verified Terraform source, under one target of the project."""

    target_key: str = Field(pattern=TARGET_KEY_PATTERN.pattern)
    source_dir: str = Field(min_length=1, max_length=200)
    repository_label: str | None = Field(default=None, min_length=1, max_length=120)
    state_key_ref: str | None = Field(default=None, min_length=1, max_length=120)
    depends_on: str | None = Field(default=None, min_length=1, max_length=280)


class ReferenceOut(BaseModel):
    label: str
    status: str


class OnboardingDraftIn(_Strict):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    version: int = Field(ge=0)


class OnboardingDraftOut(BaseModel):
    name: str
    description: str
    version: int
    updated_by: str | None = None


# Local onboarding drafts (K01). One draft per project, held in this API process so two admins can conflict
# on the version. A restart clears unsaved drafts; the project row itself is never changed by a draft write.
_DRAFT_LOCK = threading.Lock()
_ONBOARDING_DRAFTS: dict[uuid.UUID, dict[str, Any]] = {}
DRAFT_CONFLICT = "This draft was changed by someone else. Reload and try again."


def reset_onboarding_drafts() -> None:
    """Test helper: drop every in-process draft."""
    with _DRAFT_LOCK:
        _ONBOARDING_DRAFTS.clear()


def _draft_snapshot(project_id: uuid.UUID, fallback_name: str, fallback_description: str) -> OnboardingDraftOut:
    stored = _ONBOARDING_DRAFTS.get(project_id)
    if stored is None:
        return OnboardingDraftOut(name=fallback_name, description=fallback_description, version=0, updated_by=None)
    return OnboardingDraftOut(
        name=str(stored["name"]),
        description=str(stored["description"]),
        version=int(stored["version"]),
        updated_by=str(stored["updated_by"]) if stored.get("updated_by") else None,
    )


def _refuse_secret(value: str, field: str) -> None:
    if contains_secret(value):
        raise HTTPException(status_code=400, detail={"field": field, "reason": "Value looks like a secret."})


def _refuse_account_ids(body: BaseModel) -> None:
    """M3 and D1-1: no 12-digit AWS account ID in any field of a body, keys and nested values included. The reason is
    generic and the value is never echoed."""
    for field, value in body.model_dump().items():
        if contains_account_id(value):
            raise HTTPException(
                status_code=400, detail={"field": field, "reason": "Use a reference name, not an AWS account ID."}
            )


def _refuse_reference(value: str, field: str) -> None:
    """References only: no 12-digit account ID anywhere (D1-1), no ARNs, nothing that looks like a secret."""
    if has_account_id(value) or "arn:" in value.lower():
        raise HTTPException(
            status_code=400, detail={"field": field, "reason": "Use a reference name, not an ID or ARN."}
        )
    _refuse_secret(value, field)


def _refuse_role_ref(value: str, field: str) -> None:
    """GAP-3: a role reference is a name in the short name format only. An ARN and a 12-digit account ID are refused
    by the same check, so the reason stays generic and never echoes the value."""
    try:
        validate_role_ref(value)
    except DiscoveryConfigError as exc:
        raise HTTPException(
            status_code=400,
            detail={"field": field, "reason": "Use a short role reference name, not an ARN or account ID."},
        ) from exc


@router.post(
    "",
    response_model=ProjectOut,
    status_code=201,
    # The body is read raw (see below), so the published request schema is declared here (C0-2).
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": ProjectCreateIn.model_json_schema()}},
        }
    },
)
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
    body = check_project_create(raw)
    try:
        with engine.begin() as conn:
            insert_project(conn, identity, body)
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A project with this slug already exists.") from exc
    return project_out(body)


def check_project_create(raw: Any) -> ProjectCreateIn:
    """The project-create body rules: shape, no account ID, no secret-shaped name or description. Shared by the
    project route and the Create Project wizard, so both refuse the same input."""
    try:
        body = ProjectCreateIn.model_validate(raw)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc
    _refuse_account_ids(body)
    _refuse_secret(body.name, "name")
    _refuse_secret(body.description, "description")
    return body


def insert_project(conn: Connection, identity: Identity, body: ProjectCreateIn) -> uuid.UUID:
    """Writes the project, the creator's admin membership and the audit row on the caller's connection. The caller owns
    the transaction, so it can add more rows (the wizard adds its repository) in the same commit."""
    project_id = conn.execute(
        projects.insert().values(slug=body.slug, name=body.name, description=body.description).returning(projects.c.id)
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
    return project_id


def project_out(body: ProjectCreateIn) -> ProjectOut:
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
    _refuse_account_ids(body)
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
    _refuse_account_ids(body)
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
    _refuse_account_ids(body)
    _refuse_reference(body.label, "label")
    _refuse_reference(body.account_ref, "account_ref")
    if body.read_role_ref is not None:
        _refuse_role_ref(body.read_role_ref, "read_role_ref")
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
    _refuse_account_ids(body)
    _refuse_reference(body.label, "label")
    try:
        check_repo_ref(body.repo_ref)
        check_default_branch(body.default_branch)
    except ConnectionDetailError as exc:
        raise HTTPException(status_code=400, detail={"field": exc.field, "reason": exc.reason}) from exc
    _refuse_reference(body.repo_ref, "repo_ref")
    _refuse_secret(body.default_branch, "default_branch")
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


@router.post("/{slug}/targets", response_model=TargetOut, status_code=201)
def add_target(
    body: TargetIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> TargetOut:
    """GAP-1: a project administrator creates a target (AWS account + region + environment) in the project named in
    the path. `key` is unique per project; the account must be an account of the same project (by label).
    D-031: the target environment must match the account environment."""
    engine = runtime_engine(request)
    _refuse_account_ids(body)
    _refuse_reference(body.label, "label")
    environment_name = body.environment_name or body.key
    _refuse_reference(environment_name, "environment_name")
    stored_environment = normalise_for_storage(body.environment)
    try:
        validate_region(body.region_label)
    except DiscoveryConfigError as exc:
        raise HTTPException(
            status_code=400,
            detail={"field": "region_label", "reason": "must look like an AWS region name"},
        ) from exc
    _refuse_secret(body.branch, "branch")
    try:
        check_default_branch(body.branch)
    except ConnectionDetailError as exc:
        raise HTTPException(status_code=400, detail={"field": exc.field, "reason": exc.reason}) from exc
    try:
        with engine.begin() as conn:
            account = conn.execute(
                select(aws_accounts.c.id, aws_accounts.c.environment).where(
                    aws_accounts.c.project_id == ctx.project_id,
                    aws_accounts.c.label == body.aws_account_label,
                )
            ).first()
            if account is None:
                raise HTTPException(
                    status_code=400,
                    detail={"field": "aws_account_label", "reason": "No AWS account with this label in the project."},
                )
            try:
                check_target_matches_account_environment(body.environment, account.environment)
            except ConnectionDetailError as exc:
                raise HTTPException(status_code=400, detail={"field": exc.field, "reason": exc.reason}) from exc
            conn.execute(
                targets.insert().values(
                    project_id=ctx.project_id,
                    aws_account_id=account.id,
                    key=body.key,
                    label=body.label,
                    environment=stored_environment,
                    environment_name=environment_name,
                    region_label=body.region_label,
                    branch=body.branch,
                    status="active",
                )
            )
            record(
                conn,
                project_id=ctx.project_id,
                actor_type="user",
                actor_id=ctx.identity.login,
                action="target.create",
                outcome="allowed",
                target_type="target",
                target_id=body.key,
                detail={"environment": stored_environment},
            )
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A target with this key already exists.") from exc
    return TargetOut(
        key=body.key,
        label=body.label,
        environment=stored_environment,
        environment_name=environment_name,
        region_label=body.region_label,
        status="active",
    )


STACK_STATE_KEY_CONSTRAINT = "uq_stacks_project_state_key"


@router.post("/{slug}/stacks", response_model=StackOut, status_code=201)
def add_stack(
    body: StackIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> StackOut:
    """GAP-1: a project administrator creates a stack under a target of the project. The source folder must be a root
    stack of the verified Terraform source (files only). A state key is unique per project (GAP-4)."""
    engine = runtime_engine(request)
    _refuse_account_ids(body)
    if body.state_key_ref is not None:
        _refuse_secret(body.state_key_ref, "state_key_ref")
    try:
        source_dir = check_source_dir(body.source_dir)
        state_key = check_state_key_ref(body.state_key_ref) if body.state_key_ref is not None else None
        depends_on = check_depends_on(body.depends_on) if body.depends_on is not None else None
        with engine.connect() as source_conn:
            known_stacks = stack_dirs_in_source(
                configured_source_root,
                conn=source_conn,
                project_id=ctx.project_id,
                repository_label=body.repository_label,
            )
        require_stack_in_source(source_dir, known_stacks)
    except ConnectionDetailError as exc:
        raise HTTPException(status_code=400, detail={"field": exc.field, "reason": exc.reason}) from exc
    try:
        with engine.begin() as conn:
            # Serialize stack creation per project: the dependency edges are read and the cycle check runs under
            # the same project lock as the insert, so two concurrent requests cannot both pass and form a loop.
            _lock_project(conn, ctx.project_id)
            target_id = conn.execute(
                select(targets.c.id).where(
                    targets.c.project_id == ctx.project_id,
                    targets.c.key == body.target_key,
                )
            ).scalar_one_or_none()
            if target_id is None:
                raise HTTPException(
                    status_code=400,
                    detail={"field": "target_key", "reason": "No target with this key in the project."},
                )
            repository_id = None
            if body.repository_label is not None:
                repository_id = conn.execute(
                    select(repository_connections.c.id).where(
                        repository_connections.c.project_id == ctx.project_id,
                        repository_connections.c.label == body.repository_label,
                    )
                ).scalar_one_or_none()
                if repository_id is None:
                    raise HTTPException(
                        status_code=400,
                        detail={"field": "repository_label", "reason": "No repository with this label in the project."},
                    )
            new_ref = stack_ref(body.target_key, source_dir)
            if depends_on is not None:
                edge_rows = conn.execute(
                    select(targets.c.key, stacks.c.source_dir, stack_dependencies.c.depends_on_ref)
                    .select_from(
                        stacks.join(targets, targets.c.id == stacks.c.target_id).outerjoin(
                            stack_dependencies,
                            (stack_dependencies.c.stack_id == stacks.c.id)
                            & (stack_dependencies.c.project_id == stacks.c.project_id),
                        )
                    )
                    .where(stacks.c.project_id == ctx.project_id, targets.c.project_id == ctx.project_id)
                ).all()
                edges = {
                    stack_ref(row.key, row.source_dir): row.depends_on_ref
                    for row in edge_rows
                    if row.depends_on_ref
                }
                if dependency_creates_cycle(edges, new_ref, depends_on):
                    raise HTTPException(
                        status_code=400,
                        detail={"field": "depends_on", "reason": "This dependency would create a cycle."},
                    )
            stack_id = conn.execute(
                stacks.insert()
                .values(
                    project_id=ctx.project_id,
                    target_id=target_id,
                    repository_connection_id=repository_id,
                    source_dir=source_dir,
                    state_key_ref=state_key,
                    status="active",
                )
                .returning(stacks.c.id)
            ).scalar_one()
            if depends_on is not None:
                conn.execute(
                    stack_dependencies.insert().values(
                        project_id=ctx.project_id,
                        stack_id=stack_id,
                        depends_on_ref=depends_on,
                    )
                )
            record(
                conn,
                project_id=ctx.project_id,
                actor_type="user",
                actor_id=ctx.identity.login,
                action="stack.create",
                outcome="allowed",
                target_type="stack",
                target_id=body.target_key,
                detail={"source_dir": source_dir},
            )
    except IntegrityError as exc:
        if STACK_STATE_KEY_CONSTRAINT in str(exc.orig):
            raise HTTPException(status_code=409, detail="A stack with this state key already exists.") from exc
        raise HTTPException(
            status_code=409, detail="A stack with this source folder already exists for this target."
        ) from exc
    return StackOut(
        target_key=body.target_key,
        source_dir=source_dir,
        state_key_ref=state_key,
        status="active",
        depends_on=depends_on,
    )


def _project_name_row(conn: Connection, project_id: uuid.UUID) -> Row[Any]:
    return conn.execute(
        select(projects.c.name, projects.c.description).where(projects.c.id == project_id)
    ).one()


@router.get("/{slug}/onboarding-draft", response_model=OnboardingDraftOut)
def get_onboarding_draft(
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> OnboardingDraftOut:
    engine = runtime_engine(request)
    with engine.connect() as conn:
        row = _project_name_row(conn, ctx.project_id)
    with _DRAFT_LOCK:
        return _draft_snapshot(ctx.project_id, row.name, row.description)


@router.patch("/{slug}/onboarding-draft", response_model=OnboardingDraftOut)
def save_onboarding_draft(
    body: OnboardingDraftIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> OnboardingDraftOut:
    engine = runtime_engine(request)
    name = body.name.strip()
    description = body.description.strip()
    if name == "":
        raise HTTPException(
            status_code=400,
            detail={"field": "name", "reason": "Enter a name of up to 120 characters."},
        )
    _refuse_account_ids(body)
    _refuse_secret(name, "name")
    _refuse_secret(description, "description")
    with engine.begin() as conn:
        with _DRAFT_LOCK:
            current = _ONBOARDING_DRAFTS.get(ctx.project_id)
            current_version = int(current["version"]) if current is not None else 0
            if body.version != current_version:
                raise HTTPException(status_code=409, detail=DRAFT_CONFLICT)
            next_version = current_version + 1
            saved = {
                "name": name,
                "description": description,
                "version": next_version,
                "updated_by": ctx.identity.login,
            }
            _ONBOARDING_DRAFTS[ctx.project_id] = saved
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="onboarding.draft_save",
            outcome="allowed",
            target_type="onboarding_draft",
            target_id=ctx.slug,
            detail={"version": next_version},
        )
        return OnboardingDraftOut(
            name=name,
            description=description,
            version=next_version,
            updated_by=ctx.identity.login,
        )


@router.delete("/{slug}/onboarding-draft", status_code=204)
def cancel_onboarding_draft(
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> None:
    """Safe cancel: drop the draft. The project name and description stay as they are."""
    engine = runtime_engine(request)
    with engine.begin() as conn:
        with _DRAFT_LOCK:
            _ONBOARDING_DRAFTS.pop(ctx.project_id, None)
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="onboarding.draft_cancel",
            outcome="allowed",
            target_type="onboarding_draft",
            target_id=ctx.slug,
            detail={"cancelled": True},
        )
