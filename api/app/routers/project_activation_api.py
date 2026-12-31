"""Project activation and routing preview (K04). Flag project_activation. Off means 404.

Both routes need the manage_project permission (project admin). A non-member gets 404, a member without the
permission gets 403, and both are audited by require_project. The preview shows routing configuration, so a
requester or viewer cannot read it either.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.feature_flags import require_feature
from app.services.project_activation import (
    Preview,
    activate_targets,
    build_preview,
    load_snapshot,
    read_activation_digests,
    with_activation,
)

router = APIRouter(prefix="/api/v1/projects", tags=["project-activation"])
_manage = require_project("manage_project")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RouteOut(BaseModel):
    target_key: str
    target_label: str
    environment: str
    stack_source_dir: str | None
    state_key_ref: str | None
    repository_label: str | None
    status: str
    reason: str | None


class ChangeOut(BaseModel):
    code: str
    state: str
    target_key: str
    stack_source_dir: str | None
    status: str
    reason: str | None


class PreviewOut(BaseModel):
    project_slug: str
    digest: str
    routes: list[RouteOut]
    changes: list[ChangeOut]
    changes_total: int
    eligible_target_keys: list[str]
    active_target_keys: list[str]
    stale_activation: bool


class ActivateIn(_Strict):
    preview_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    target_keys: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(min_length=1, max_length=50)


class ActivateOut(BaseModel):
    project_slug: str
    digest: str
    activated_target_keys: list[str]


def _preview_out(preview: Preview) -> PreviewOut:
    return PreviewOut(
        project_slug=preview.project_slug,
        digest=preview.digest,
        routes=[RouteOut(**route.__dict__) for route in preview.routes],
        changes=[ChangeOut(**change.__dict__) for change in preview.changes],
        changes_total=preview.changes_total,
        eligible_target_keys=list(preview.eligible_target_keys),
        active_target_keys=list(preview.active_target_keys),
        stale_activation=preview.stale_activation,
    )


def _current_preview(conn: Any, ctx: ProjectContext) -> Preview:
    snapshot = load_snapshot(conn, ctx.project_id, ctx.slug)
    preview = build_preview(snapshot)
    return with_activation(preview, read_activation_digests(conn, ctx.project_id))


@router.get(
    "/{slug}/activation/preview",
    response_model=PreviewOut,
    dependencies=[Depends(require_feature("project_activation"))],
)
def get_activation_preview(
    request: Request,
    ctx: ProjectContext = Depends(_manage),
) -> PreviewOut:
    """The routing this project would use: each target and stack, and where each open change would route."""
    engine = runtime_engine(request)
    with engine.connect() as conn:
        return _preview_out(_current_preview(conn, ctx))


@router.post(
    "/{slug}/activation",
    response_model=ActivateOut,
    status_code=201,
    dependencies=[Depends(require_feature("project_activation"))],
)
def activate_project(
    body: ActivateIn,
    request: Request,
    ctx: ProjectContext = Depends(_manage),
) -> ActivateOut:
    """Activate the named targets, only under the routing the caller reviewed (preview_digest) and only when each
    named target is routable. A fixture or simulated target is refused. A refusal is audited and changes nothing."""
    engine = runtime_engine(request)
    with engine.begin() as conn:
        preview = _current_preview(conn, ctx)
        outcome = activate_targets(
            conn,
            project_id=ctx.project_id,
            actor_login=ctx.identity.login,
            preview=preview,
            preview_digest=body.preview_digest,
            target_keys=body.target_keys,
        )
    if not outcome.ok:
        detail: dict[str, Any] = {"code": outcome.code}
        if outcome.code == "stale_preview":
            detail["message"] = "The routing changed since you reviewed it. Review the preview again."
            raise HTTPException(status_code=409, detail=detail)
        if outcome.code == "unknown_target":
            # The unknown key is not echoed back: the caller gets the fixed reason only.
            detail["message"] = "A selected target is not in this project."
            raise HTTPException(status_code=400, detail=detail)
        detail["refused"] = [r.__dict__ for r in outcome.refused]
        raise HTTPException(status_code=409, detail=detail)
    return ActivateOut(
        project_slug=ctx.slug,
        digest=preview.digest,
        activated_target_keys=list(outcome.activated_target_keys),
    )
