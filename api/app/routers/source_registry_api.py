"""Named Source Registry routes (D6): list the registry's names, and link a repository connection to one name.

Names only. A path is never accepted from the UI and never returned. Linking needs manage_project and writes an audit
record. The registry itself is the operator's file (SBE_SOURCE_REGISTRY_FILE), read on each request.
"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import update

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import repository_connections
from app.discovery.source_registry import RegistryError, load_registry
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
