"""Onboarding disconnect (K05). Removes one connection reference of a project from onboarding.

Off unless the `onboarding_edit` feature is on (D-035): the route answers 404. Only the reference name is removed,
never a value. Each call writes one audit row in PostgreSQL, allowed or refused. The caller needs the manage_project
role on the project, checked by require_project on every call.

Not mounted by app.main directly: the router is listed in app.routers.extensions.ROUTERS.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Path, Request

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.feature_flags import require_feature
from app.services.audit import record
from app.services.connections import ConnectionRefused, disconnect_reference

router = APIRouter(
    prefix="/api/v1/projects/{slug}/onboarding-connections",
    tags=["onboarding"],
    dependencies=[Depends(require_feature("onboarding_edit"))],
)


@router.delete("/{kind}/{label}", status_code=204)
def disconnect_onboarding_connection(
    request: Request,
    kind: str = Path(..., max_length=16),
    label: str = Path(..., max_length=120),
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> None:
    engine = runtime_engine(request)
    target = f"{kind}/{label}"
    try:
        disconnect_reference(project=ctx.slug, kind=kind, label=label)
    except ConnectionRefused as exc:
        with engine.begin() as conn:
            record(
                conn,
                project_id=ctx.project_id,
                actor_type="user",
                actor_id=ctx.identity.login,
                action="connection.disconnect",
                outcome="refused",
                target_type="connection_ref",
                target_id=target,
                detail={"kind": kind},
            )
        raise HTTPException(status_code=404, detail="not found") from exc
    with engine.begin() as conn:
        record(
            conn,
            project_id=ctx.project_id,
            actor_type="user",
            actor_id=ctx.identity.login,
            action="connection.disconnect",
            outcome="allowed",
            target_type="connection_ref",
            target_id=target,
            detail={"kind": kind},
        )
