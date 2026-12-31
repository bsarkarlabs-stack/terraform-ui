"""K03 connection references and simulated tests. Flag connection_tests. Off means 404."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.auth.rbac import ProjectContext, require_project
from app.feature_flags import require_feature
from app.services.connections import ConnectionRefused, list_references, save_reference, simulate_test

router = APIRouter(prefix="/api/v1", tags=["connections"])


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConnectionRefIn(_Strict):
    kind: str = Field(min_length=1, max_length=16)
    label: str = Field(min_length=1, max_length=120)
    reference: str = Field(min_length=1, max_length=120)


class ConnectionRefOut(BaseModel):
    kind: str
    label: str
    reference: str


class ConnectionTestIn(_Strict):
    kind: str = Field(min_length=1, max_length=16)
    label: str = Field(min_length=1, max_length=120)


class ConnectionTestOut(BaseModel):
    status: str
    reason: str | None
    checked_at: str | None


@router.get(
    "/projects/{slug}/connection-refs",
    response_model=list[ConnectionRefOut],
    dependencies=[Depends(require_feature("connection_tests"))],
)
def list_project_connections(
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[dict[str, str]]:
    return list_references(project=ctx.slug)


@router.post(
    "/projects/{slug}/connection-refs",
    response_model=ConnectionRefOut,
    status_code=201,
    dependencies=[Depends(require_feature("connection_tests"))],
)
def add_project_connection(
    body: ConnectionRefIn,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> dict[str, str]:
    try:
        return save_reference(project=ctx.slug, kind=body.kind, label=body.label, reference=body.reference)
    except ConnectionRefused as exc:
        raise HTTPException(status_code=400, detail="invalid connection reference") from exc


@router.post(
    "/projects/{slug}/connection-refs/test",
    response_model=ConnectionTestOut,
    dependencies=[Depends(require_feature("connection_tests"))],
)
def test_project_connection(
    body: ConnectionTestIn,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> dict[str, str | None]:
    try:
        # save_reference stores the stripped label, so the lookup must use the same form.
        result = simulate_test(project=ctx.slug, kind=body.kind, label=body.label.strip(), retry=False)
    except ConnectionRefused as exc:
        raise HTTPException(status_code=404, detail="not found") from exc
    return {"status": result.status, "reason": result.reason, "checked_at": result.checked_at}


@router.post(
    "/projects/{slug}/connection-refs/retry",
    response_model=ConnectionTestOut,
    dependencies=[Depends(require_feature("connection_tests"))],
)
def retry_project_connection(
    body: ConnectionTestIn,
    ctx: ProjectContext = Depends(require_project("manage_project")),
) -> dict[str, str | None]:
    try:
        result = simulate_test(project=ctx.slug, kind=body.kind, label=body.label.strip(), retry=True)
    except ConnectionRefused as exc:
        raise HTTPException(status_code=404, detail="not found") from exc
    return {"status": result.status, "reason": result.reason, "checked_at": result.checked_at}
