"""J02 second-client provisioning and client offboarding. Flag client_lifecycle. Off means 404.

Both routes need a platform administrator (identity.platform_admin, read from the database on every request).
A refused caller gets 403 and an audit row, like create_project.

Offboarding archives the project in one transaction. Every project route then answers 404 on the next request
(app/auth/rbac.py requires status "active"). The project's secret and connection references are dropped too.
Memberships and audit rows are kept, so the history survives.
"""

from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, select, update
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity, current_identity, runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import project_memberships, projects, users
from app.discovery.config import has_account_id
from app.domain.secret_check import contains_secret
from app.feature_flags import require_feature
from app.secrets.reference import list_references as list_secret_references
from app.secrets.reference import revoke_reference
from app.services.audit import record
from app.services.connections import forget_project_connections

router = APIRouter(
    prefix="/api/v1",
    tags=["client-lifecycle"],
    dependencies=[Depends(require_feature("client_lifecycle"))],
)

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")
LOGIN_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClientProvisionIn(_Strict):
    slug: str = Field(pattern=SLUG_PATTERN.pattern)
    name: str = Field(min_length=1, max_length=120)
    admin_login: str = Field(pattern=LOGIN_PATTERN.pattern)


class ClientOut(BaseModel):
    slug: str
    name: str
    status: str


class OffboardIn(_Strict):
    confirm_slug: str = Field(min_length=1, max_length=64)


class OffboardOut(BaseModel):
    slug: str
    status: str
    secret_references_revoked: int
    connection_references_removed: int


def _require_platform_admin(engine: Engine, identity: Identity, action: str, slug: str | None) -> None:
    if identity.platform_admin:
        return
    with engine.begin() as conn:
        record(
            conn,
            project_id=None,
            actor_type="user",
            actor_id=identity.login,
            action="access.denied",
            outcome="denied",
            target_type="project",
            target_id=slug,
            detail={"permission": action},
        )
    raise HTTPException(status_code=403, detail="not allowed for your role")


def _refuse_text(value: str, field: str) -> None:
    if contains_secret(value) or has_account_id(value):
        raise HTTPException(status_code=400, detail={"field": field, "reason": "Value is not allowed."})


@router.post("/client-lifecycle/clients", response_model=ClientOut, status_code=201)
def provision_client(
    body: ClientProvisionIn,
    request: Request,
    identity: Identity = Depends(current_identity),
) -> ClientOut:
    engine = runtime_engine(request)
    _require_platform_admin(engine, identity, "provision_client", body.slug)
    _refuse_text(body.name, "name")
    with engine.begin() as conn:
        admin = conn.execute(
            select(users.c.id).where(users.c.login == body.admin_login, users.c.status == "active")
        ).scalar_one_or_none()
        if admin is None:
            raise HTTPException(status_code=400, detail="admin_login is not an active user")
        try:
            project_id: uuid.UUID = conn.execute(
                projects.insert().values(slug=body.slug, name=body.name).returning(projects.c.id)
            ).scalar_one()
        except IntegrityError as exc:
            raise HTTPException(status_code=409, detail="A project with this slug already exists.") from exc
        conn.execute(project_memberships.insert().values(project_id=project_id, user_id=admin, role="admin"))
        record(
            conn,
            project_id=project_id,
            actor_type="user",
            actor_id=identity.login,
            action="client.provision",
            outcome="allowed",
            target_type="project",
            target_id=body.slug,
            detail={"admin_login": body.admin_login},
        )
    return ClientOut(slug=body.slug, name=body.name, status="active")


@router.post("/projects/{slug}/offboarding", response_model=OffboardOut)
def offboard_client(
    body: OffboardIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> OffboardOut:
    engine = runtime_engine(request)
    _require_platform_admin(engine, ctx.identity, "offboard_client", ctx.slug)
    if body.confirm_slug != ctx.slug:
        raise HTTPException(status_code=400, detail="confirm_slug must match the project slug")
    with engine.begin() as conn:
        conn.execute(select(projects.c.id).where(projects.c.id == ctx.project_id).with_for_update()).first()
        conn.execute(update(projects).where(projects.c.id == ctx.project_id).values(status="archived"))
        memberships = conn.execute(
            select(project_memberships.c.id).where(project_memberships.c.project_id == ctx.project_id)
        ).all()
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="client.offboard",
            outcome="allowed",
            target_type="project",
            target_id=ctx.slug,
            detail={"memberships_kept": len(memberships)},
        )
    # Reference invalidation after the commit. Both stores are in memory and keep no value.
    revoked = 0
    for reference in list_secret_references(project=ctx.slug):
        revoke_reference(reference.name, project=ctx.slug)
        revoked += 1
    removed = forget_project_connections(project=ctx.slug)
    return OffboardOut(
        slug=ctx.slug,
        status="archived",
        secret_references_revoked=revoked,
        connection_references_removed=removed,
    )
