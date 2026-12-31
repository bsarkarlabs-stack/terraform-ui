"""Named Source Registry routes (D6): list the registry's names, and link a repository connection to one name.

Names only. A path is never accepted from the UI and never returned. Linking needs manage_project and writes an audit
record. The registry itself is the operator's file (SBE_SOURCE_REGISTRY_FILE), read on each request.
"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import projects, repository_connections
from app.discovery.source_registry import RegistryError, load_registry
from app.domain.workspace_mode import DEFAULT_MODE, REASON_UNKNOWN_MODE, is_valid_mode
from app.feature_flags import require_feature
from app.services.audit import record

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


class SourceNamesOut(BaseModel):
    names: list[str]


class LinkSourceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_name: str | None = Field(default=None, max_length=63)


class LinkSourceOut(BaseModel):
    label: str
    source_name: str | None


@router.get("/{slug}/source-registry", response_model=SourceNamesOut)
def list_source_names(
    ctx: ProjectContext = Depends(require_project("read")),
) -> dict[str, list[str]]:
    try:
        names = sorted(load_registry(os.environ))
    except RegistryError:
        names = []  # an unreadable registry offers no names; its content is never shown
    return {"names": names}


@router.patch("/{slug}/repositories/{label}/source", response_model=LinkSourceOut)
def link_repository_source(
    label: str,
    body: LinkSourceIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> dict[str, str | None]:
    engine = runtime_engine(request)
    name = body.source_name.strip() if body.source_name and body.source_name.strip() else None
    if name is not None:
        try:
            known = load_registry(os.environ)
        except RegistryError as exc:
            raise HTTPException(status_code=400, detail="source registry is not available") from exc
        if name not in known:
            raise HTTPException(status_code=400, detail="unknown source name")
    with engine.begin() as conn:
        result = conn.execute(
            update(repository_connections)
            .where(repository_connections.c.project_id == ctx.project_id, repository_connections.c.label == label)
            .values(source_name=name)
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="not found")
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="repository.link_source",
            outcome="allowed",
            target_type="repository",
            target_id=label,
            detail={"source_name": name},
        )
    return {"label": label, "source_name": name}


class WorkspaceModeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: str = Field(max_length=16)


class WorkspaceModeOut(BaseModel):
    mode: str


@router.get(
    "/{slug}/workspace-mode",
    response_model=WorkspaceModeOut,
    dependencies=[Depends(require_feature("workspace_mode"))],
)
def read_workspace_mode(
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> dict[str, str]:
    with runtime_engine(request).connect() as conn:
        mode = conn.execute(select(projects.c.workspace_mode).where(projects.c.id == ctx.project_id)).scalar()
    return {"mode": mode or DEFAULT_MODE}


@router.put(
    "/{slug}/workspace-mode",
    response_model=WorkspaceModeOut,
    dependencies=[Depends(require_feature("workspace_mode"))],
)
def set_workspace_mode(
    body: WorkspaceModeIn,
    request: Request,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> dict[str, str]:
    """isolated (the default) or worktree. Changing it affects the next claim only; existing claims keep their mode."""
    if not is_valid_mode(body.mode):
        raise HTTPException(status_code=400, detail=REASON_UNKNOWN_MODE)
    engine = runtime_engine(request)
    with engine.begin() as conn:
        conn.execute(update(projects).where(projects.c.id == ctx.project_id).values(workspace_mode=body.mode))
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="project.workspace_mode",
            outcome="allowed",
            target_type="project",
            target_id=str(ctx.project_id),
            detail={"mode": body.mode},
        )
    return {"mode": body.mode}
