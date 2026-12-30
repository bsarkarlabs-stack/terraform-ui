"""Inventory and discovery runs over HTTP (phase 02d, D.5). Routes only: parse input, check membership, call service.

- Every route checks project membership through require_project. A caller outside the project gets 404 (D5-1..D5-4).
- Starting a run needs the Idempotency-Key header (400 when missing) and the admin or requester role. A viewer gets 403
  and the denial is audited (T-D5-03). A replay with the same key returns 200 and the existing run.
- The response carries sanitized fields only: identifiers, names, statuses and allowlisted attributes. No ARN, no
  account ID, no error message.
- D04: each item says how it relates to its target's latest refresh (`freshness`), and GET
  /inventory/{item_id}/impact previews what a change to it would also touch. Both are read only.
- D.12: GET /inventory/{item_id}/import-eligibility returns eligible, locked or unknown with a fixed reason. Read only.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Row

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.registry.network_facts import target_vpcs
from app.services.inventory import (
    IMPORT_REASON_MESSAGES,
    SCHEDULER_KEY_PREFIX,
    change_impact,
    execute_run,
    get_item,
    get_run,
    import_eligibility,
    list_items,
    list_runs,
    selector_options,
    start_run,
    visible_target_id_for_key,
)

router = APIRouter(prefix="/api/v1/projects/{slug}", tags=["inventory"])

ResourceType = Literal[
    "vpc",
    "subnet",
    "security_group",
    "route_table",
    "ami",
    "instance",
    "instance_profile",
    "key_pair",
]
SourceStatus = Literal["ok", "partial", "failed", "not_run", "pending"]
DeploymentStatus = Literal["deployed", "not_deployed", "unknown", "not_verified", "pending"]
OwnershipStatus = Literal["managed", "unmanaged", "unknown", "not_verified", "pending"]


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class RunOut(BaseModel):
    id: str
    kind: str
    target: str
    status: str
    error_code: str | None
    item_count: int
    started_at: str
    finished_at: str | None


class ItemOut(BaseModel):
    id: str
    target: str
    account_ref: str
    region: str
    stack: str | None
    terraform_address: str | None
    resource_type: str
    identifier: str
    name: str | None
    source_status: str
    deployment_status: str
    deployment_reason: str | None = None  # why deployment_status is not_verified (DEF-10), else null
    ownership_status: str
    ownership_reason: str | None = None  # why ownership_status is not_verified (DEF-10), else null
    attributes: dict[str, str]
    observed_run_id: str
    observed_at: str
    source_revision: str | None = None  # the commit of the Terraform source that defines the item, else null
    freshness: Literal["current", "incomplete", "stale"]
    freshness_reason: str | None = None  # why it is not current: a fixed code, never a provider message


class InventoryPage(BaseModel):
    items: list[ItemOut]


class RunPage(BaseModel):
    runs: list[RunOut]


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def _run_out(row: Row[Any]) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "kind": str(row.kind),
        "target": str(row.target),
        "status": str(row.status),
        "error_code": row.error_code,
        "item_count": int(row.item_count),
        "started_at": _iso(row.started_at) or "",
        "finished_at": _iso(row.finished_at),
    }


def _item_out(row: dict[str, Any]) -> dict[str, Any]:
    """One item for the browser. `row` is gated by the service (DEF-10), so its statuses are the effective ones."""
    return {
        "id": str(row["id"]),
        "target": str(row["target"]),
        "account_ref": str(row["account_ref"]),
        "region": str(row["region"]),
        "stack": row["stack"],
        "terraform_address": row["terraform_address"],
        "resource_type": str(row["resource_type"]),
        "identifier": str(row["identifier"]),
        "name": row["name"],
        "source_status": str(row["source_status"]),
        "deployment_status": str(row["deployment_status"]),
        "deployment_reason": row["deployment_reason"],
        "ownership_status": str(row["ownership_status"]),
        "ownership_reason": row["ownership_reason"],
        "attributes": {str(k): str(v) for k, v in dict(row["attributes"] or {}).items()},
        "observed_run_id": str(row["observed_run_id"]),
        "observed_at": _iso(row["observed_at"]) or "",
        "source_revision": row["source_revision"],
        "freshness": row["freshness"],
        "freshness_reason": row["freshness_reason"],
    }


@router.get("/inventory", response_model=InventoryPage)
def list_inventory(
    request: Request,
    target: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    resource_type: ResourceType | None = None,
    source_status: SourceStatus | None = None,
    deployment_status: DeploymentStatus | None = None,
    ownership_status: OwnershipStatus | None = None,
    ctx: ProjectContext = Depends(require_project("read")),
) -> dict[str, Any]:
    with runtime_engine(request).connect() as conn:
        target_id: uuid.UUID | None = None
        if target is not None:
            target_id = visible_target_id_for_key(conn, ctx, target)  # hidden answers like unknown (M4)
            if target_id is None:
                raise HTTPException(status_code=404, detail="not found")
        rows = list_items(
            conn,
            ctx,
            target_id=target_id,
            resource_type=resource_type,
            source_status=source_status,
            deployment_status=deployment_status,
            ownership_status=ownership_status,
        )
    return {"items": [_item_out(row) for row in rows]}


@router.get("/inventory/{item_id}", response_model=ItemOut)
def item_detail(
    request: Request, item_id: uuid.UUID, ctx: ProjectContext = Depends(require_project("read"))
) -> dict[str, Any]:
    with runtime_engine(request).connect() as conn:
        row = get_item(conn, ctx, item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    return _item_out(row)


ImportStatus = Literal["eligible", "locked", "unknown"]


class ImportEligibilityOut(BaseModel):
    item_id: str
    status: ImportStatus
    reason: str | None
    message: str | None


@router.get("/inventory/{item_id}/import-eligibility", response_model=ImportEligibilityOut)
def item_import_eligibility(
    request: Request, item_id: uuid.UUID, ctx: ProjectContext = Depends(require_project("read"))
) -> dict[str, Any]:
    """D.12: read only. Makes no AWS call and writes nothing. Creating an import request is Stage E."""
    with runtime_engine(request).connect() as conn:
        result = import_eligibility(conn, ctx, item_id)
    if result is None:
        raise HTTPException(status_code=404, detail="not found")
    return {
        "item_id": str(result.item_id),
        "status": result.status,
        "reason": result.reason,
        "message": None if result.reason is None else IMPORT_REASON_MESSAGES[result.reason],
    }


class ImpactRequestOut(BaseModel):
    code: str
    operation: str
    resource_type: str
    state: str
    target: str


class ImpactOut(BaseModel):
    item_id: str
    sharing: Literal["shared", "unknown"]  # never "not shared": see attachments
    attachments: Literal["not_collected"]  # discovery does not read which AWS resources use an item
    # Terraform addresses in the same stack. Empty and declared_users_read false when they were not read (D04): an
    # empty list alone never means "nothing uses it".
    declared_users: list[str]
    declared_users_read: bool
    declared_user_count: int | None
    other_targets: list[str]
    open_requests: list[ImpactRequestOut]
    open_request_count: int


@router.get("/inventory/{item_id}/impact", response_model=ImpactOut)
def item_change_impact(
    request: Request, item_id: uuid.UUID, ctx: ProjectContext = Depends(require_project("read"))
) -> dict[str, Any]:
    """D04: what a change to this item would also touch, as far as the platform knows. No AWS call and no write."""
    with runtime_engine(request).connect() as conn:
        impact = change_impact(conn, ctx, item_id)
    if impact is None:
        raise HTTPException(status_code=404, detail="not found")
    return {
        "item_id": str(impact.item_id),
        "sharing": impact.sharing,
        "attachments": "not_collected",
        "declared_users": impact.declared_users or [],
        "declared_users_read": impact.declared_users is not None,
        "declared_user_count": impact.declared_user_count,
        "other_targets": impact.other_targets,
        "open_requests": impact.open_requests,
        "open_request_count": impact.open_request_count,
    }


@router.post("/discovery/runs", response_model=RunOut, status_code=202)
def start_discovery_run(
    body: RunIn,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)],
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> dict[str, Any]:
    # R5: the `slot:` prefix belongs to the scheduler's slot keys. A caller key with that prefix would pre-empt a
    # scheduled slot, so it is refused before anything is written.
    if idempotency_key.startswith(SCHEDULER_KEY_PREFIX):
        raise HTTPException(status_code=400, detail="this Idempotency-Key is reserved")
    engine = runtime_engine(request)
    with engine.begin() as conn:
        started = start_run(conn, ctx, body.target, idempotency_key)
        run = get_run(conn, started.run_id) if started.run_id is not None else None
    # The denial and the conflict are committed above; only the answer is decided here.
    if started.outcome == "denied":
        raise HTTPException(status_code=403, detail="not allowed for your role or target")
    if started.outcome == "not_found":
        raise HTTPException(status_code=404, detail="not found")
    if started.outcome == "no_account":
        raise HTTPException(status_code=409, detail="no AWS account is connected to this target")
    if started.outcome == "conflict":
        raise HTTPException(status_code=409, detail="this Idempotency-Key was used for another target")
    if run is None or started.run_id is None:
        raise HTTPException(status_code=500, detail="internal error")
    if started.outcome == "created":
        background.add_task(execute_run, engine, started.run_id)
    else:
        response.status_code = 200  # idempotent replay: the same run, not a new one
    return _run_out(run)


@router.get("/discovery/runs", response_model=RunPage)
def list_discovery_runs(request: Request, ctx: ProjectContext = Depends(require_project("read"))) -> dict[str, Any]:
    with runtime_engine(request).connect() as conn:
        rows = list_runs(conn, ctx)
    return {"runs": [_run_out(row) for row in rows]}


SelectorKind = Literal["ami", "vpc", "subnet", "security_group", "route_table", "instance_profile"]


class SelectorOption(BaseModel):
    id: str
    value: str
    label: str
    ownership_status: str


class SelectorPage(BaseModel):
    kind: str
    target: str
    options: list[SelectorOption]


def _selector_label(name: str | None, identifier: str) -> str:
    return f"{name} ({identifier})" if name and name != identifier else identifier


@router.get("/targets/{target}/selectors/{kind}", response_model=SelectorPage)
def selector_values(
    request: Request,
    target: str,
    kind: SelectorKind,
    ctx: ProjectContext = Depends(require_project("read")),
) -> dict[str, Any]:
    """Form values for one selector kind (D.6). The value is the cloud identifier; the label is for display only."""
    with runtime_engine(request).connect() as conn:
        target_id = visible_target_id_for_key(conn, ctx, target)
        if target_id is None:
            raise HTTPException(status_code=404, detail="not found")
        rows = selector_options(conn, ctx, target_id, kind)
        options = [
            {
                "id": str(row["id"]),
                "value": str(row["identifier"]),
                "label": _selector_label(row["name"], str(row["identifier"])),
                "ownership_status": str(row["ownership_status"]),
            }
            for row in rows
        ]
        # F1: New change reads this selector. When inventory has no usable VPC, local/test forms still use the labelled
        # mock VPC that /vpcs returns (GAP-27). Production never invents that fixture.
        if kind == "vpc" and not options:
            for vpc in target_vpcs(conn, ctx, target_id, target, request.app.state.app_settings.app_env):
                options.append(
                    {
                        "id": vpc.facts.vpc_id,
                        "value": vpc.facts.vpc_id,
                        "label": _selector_label(vpc.name, vpc.facts.vpc_id),
                        "ownership_status": "unmanaged",
                    }
                )
    return {"kind": kind, "target": target, "options": options}
