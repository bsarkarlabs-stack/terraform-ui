"""Persistent request endpoints (B.3). Every route is project-scoped through require_project, and writes and reads
on a target go through the target-level check (B.2)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, target_allowed, visible_target_ids
from app.services.requests_db import create_request, dashboard_actor, get_request, list_requests, target_id_for

router = APIRouter(prefix="/api/v1/projects/{slug}/requests", tags=["requests"])


class CreateRequestIn(BaseModel):
    target_key: str = Field(min_length=1, max_length=64)
    operation: Literal["create", "modify"]
    resource_type: str = Field(min_length=3, max_length=128)
    summary: str = Field(min_length=3, max_length=200)
    configuration: dict[str, Any] = Field(default_factory=dict)


class RequestOut(BaseModel):
    code: str
    state: str
    origin: str
    operation: str
    resource_type: str
    summary: str
    target_key: str
    created_at: str


class HistoryOut(BaseModel):
    from_state: str | None
    to_state: str
    actor_type: str
    actor_id: str
    reason: str | None
    at: str


class RequestDetailOut(RequestOut):
    history: list[HistoryOut]


@router.get("", response_model=list[RequestOut])
def list_all(request: Request, ctx: ProjectContext = Depends(require_project("read"))) -> list[dict[str, Any]]:
    with runtime_engine(request).connect() as conn:
        visible = visible_target_ids(conn, ctx, "read")
        return list_requests(conn, ctx.project_id, visible)


@router.post("", response_model=RequestOut, status_code=201)
def create(
    body: CreateRequestIn,
    request: Request,
    response: Response,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)],
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> dict[str, Any]:
    with runtime_engine(request).begin() as conn:
        target_uuid = target_id_for(conn, ctx.project_id, body.target_key)
        if not target_allowed(conn, ctx, target_uuid, "create_request", body.target_key):
            allowed = False
        else:
            allowed = True
            _, code, created = create_request(
                conn,
                project_id=ctx.project_id,
                actor=dashboard_actor(ctx.identity),
                idempotency_key=idempotency_key,
                target_key=body.target_key,
                operation=body.operation,
                resource_type=body.resource_type,
                summary=body.summary,
                configuration=body.configuration,
            )
            detail = get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))
    if not allowed:  # the denial is already committed above
        raise HTTPException(status_code=403, detail="not allowed on this target")
    if not created:
        response.status_code = 200  # idempotent replay: the same request, not a new one
    detail.pop("history", None)
    return detail


@router.get("/{code}", response_model=RequestDetailOut)
def detail(request: Request, code: str, ctx: ProjectContext = Depends(require_project("read"))) -> dict[str, Any]:
    with runtime_engine(request).connect() as conn:
        return get_request(conn, ctx.project_id, code, visible_target_ids(conn, ctx, "read"))
