"""Network forms: VPC lookup, subnet and security-group checks
and requests, inside one project (C9-1, B.2, B.8).

Every route is project-scoped: the caller must be a member, and
the target must be one of this project's targets that the caller
may see. A target the caller cannot see is answered with 404, the
same as a target that does not exist, so the route never confirms
another project's data. The VPC facts come from the target's
inventory (app/registry/network_facts.py); the browser never
supplies account or region data.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.db.inventory import inventory_items
from app.db.schema import targets
from app.domain.subnet_validation import SubnetRequest
from app.registry.network_facts import target_vpcs
from app.registry.security_group_rules import validate_security_group
from app.registry.target_vpc import TargetVpc
from app.routers.requests_api import CreateRequestIn, RequestOut
from app.routers.requests_api import create as create_change_request
from app.schemas.inventory import SubnetOut, VpcOut
from app.schemas.subnet import SubnetValidateResponse
from app.services.inventory import selector_options
from app.services.requests_db import check_account_ids
from app.services.subnet_pilot import PilotOutcome, plan_private_subnet

router = APIRouter(prefix="/api/v1/projects/{slug}", tags=["subnets"])


IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)]
_FIELD_ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": SubnetValidateResponse, "description": "Field errors; nothing is created."}
}


class SubnetValidateRequest(BaseModel):
    """Subnet check body. Empty CIDR is left to the subnet rules (F9)."""

    model_config = ConfigDict(extra="forbid")

    target_key: str = Field(min_length=1, max_length=64)
    vpc_id: str = Field(min_length=1, max_length=64)
    subnet_name: str = Field(min_length=1, max_length=63)
    cidr: str = Field(max_length=18)
    az: str = Field(min_length=1, max_length=64)
    route_table_id: str = Field(min_length=1, max_length=64)


class SubnetCreateRequest(SubnetValidateRequest):
    summary: str = Field(min_length=3, max_length=200)


class SecurityGroupValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_key: str = Field(min_length=1, max_length=64)
    vpc_id: str = Field(min_length=1, max_length=64)
    group_name: str = Field(min_length=1, max_length=63)
    direction: Literal["ingress", "egress"]
    protocol: Literal["tcp", "udp", "icmp", "all"]
    from_port: int | None = None
    to_port: int | None = None
    cidr: str | None = Field(default=None, max_length=18)
    source_group_id: str | None = Field(default=None, max_length=64)
    affected_consumers: str = Field(max_length=500)


class SecurityGroupCreateRequest(SecurityGroupValidateRequest):
    summary: str = Field(min_length=3, max_length=200)


def _require_visible_target(conn: Connection, ctx: ProjectContext, target_key: str, permission: str) -> uuid.UUID:
    row = conn.execute(
        select(targets.c.id).where(targets.c.project_id == ctx.project_id, targets.c.key == target_key)
    ).first()
    visible = visible_target_ids(conn, ctx, permission)
    if row is None or (visible is not None and row.id not in visible):
        raise HTTPException(status_code=404, detail="Target not found.")
    return uuid.UUID(str(row.id))


def _vpcs(conn: Connection, request: Request, ctx: ProjectContext, target_id: uuid.UUID, key: str) -> list[TargetVpc]:
    return target_vpcs(conn, ctx, target_id, key, request.app.state.app_settings.app_env)


def _find_vpc(vpcs: list[TargetVpc], vpc_id: str) -> TargetVpc:
    vpc = next((v for v in vpcs if v.facts.vpc_id == vpc_id), None)
    if vpc is None:
        raise HTTPException(status_code=404, detail="VPC not found for this target.")
    return vpc


def _refused(errors: dict[str, str]) -> JSONResponse:
    # Invalid input: 400 with field errors. Nothing is stored.
    return JSONResponse(status_code=400, content={"valid": False, "errors": errors})


@router.get("/targets/{target_key}/vpcs", response_model=list[VpcOut])
def list_vpcs(
    target_key: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[VpcOut]:
    with runtime_engine(request).connect() as conn:
        target_id = _require_visible_target(conn, ctx, target_key, "read")
        vpcs = _vpcs(conn, request, ctx, target_id, target_key)
    return [
        VpcOut(
            id=v.facts.vpc_id,
            name=v.name,
            cidr=v.facts.cidr,
            azs=list(v.facts.azs),
            route_tables=list(v.facts.route_table_ids),
            subnets=[SubnetOut(name=s.name, cidr=s.cidr) for s in v.facts.subnets],
        )
        for v in vpcs
    ]


def _subnet_outcome(body: SubnetValidateRequest, request: Request, ctx: ProjectContext) -> PilotOutcome:
    with runtime_engine(request).connect() as conn:
        target_id = _require_visible_target(conn, ctx, body.target_key, "create_request")
        vpc = _find_vpc(_vpcs(conn, request, ctx, target_id, body.target_key), body.vpc_id)
    # The pilot plan is the one source of the subnet rules: it accepts only a request that adds exactly one subnet.
    return plan_private_subnet(
        SubnetRequest(
            vpc_id=body.vpc_id,
            subnet_name=body.subnet_name,
            cidr=body.cidr,
            az=body.az,
            route_table_id=body.route_table_id,
        ),
        vpc.facts,
    )


def _subnet_errors(body: SubnetValidateRequest, request: Request, ctx: ProjectContext) -> dict[str, str]:
    return _subnet_outcome(body, request, ctx).errors


SUBNET_PILOT_FLAG = "subnet_pilot"


def _pilot_enabled(request: Request) -> bool:
    """H01 pilot flag. Off hides the pilot plan route (404). It never changes the existing validate or create routes."""
    return SUBNET_PILOT_FLAG in request.app.state.app_settings.features


class PilotPlanOut(BaseModel):
    valid: bool
    errors: dict[str, str]
    plan: dict[str, Any] | None


@router.post("/subnets/pilot/plan", response_model=PilotPlanOut, responses=_FIELD_ERRORS)
def pilot_plan(
    body: SubnetValidateRequest,
    request: Request,
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> Any:
    """The planned change of an accepted subnet: one addition and nothing else. Answers 404 while the pilot is off."""
    if not _pilot_enabled(request):
        raise HTTPException(status_code=404, detail="Not found")
    outcome = _subnet_outcome(body, request, ctx)
    if outcome.plan is None:
        return JSONResponse(status_code=400, content={"valid": False, "errors": outcome.errors, "plan": None})
    plan = outcome.plan
    return PilotPlanOut(
        valid=True,
        errors={},
        plan={
            "resource_type": plan.resource_type,
            "additions": plan.additions,
            "replacements": plan.replacements,
            "updates": plan.updates,
            "destroys": plan.destroys,
            "summary": plan.summary(),
        },
    )


@router.post("/subnets/validate", response_model=SubnetValidateResponse, responses=_FIELD_ERRORS)
def validate(
    body: SubnetValidateRequest,
    request: Request,
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> Any:
    errors = _subnet_errors(body, request, ctx)
    return _refused(errors) if errors else SubnetValidateResponse(valid=True, errors={})


@router.post("/subnets/requests", response_model=RequestOut, status_code=201, responses=_FIELD_ERRORS)
def create_subnet_request(
    body: SubnetCreateRequest,
    request: Request,
    response: Response,
    idempotency_key: IdempotencyKey,
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> Any:
    """Validate, then create through the same request service and checks as POST /requests."""
    check_account_ids(body.target_key, body.summary, body.model_dump())
    errors = _subnet_errors(body, request, ctx)
    if errors:
        return _refused(errors)
    change = CreateRequestIn(
        target_key=body.target_key,
        operation="create",
        resource_type="aws_subnet",
        summary=body.summary,
        configuration={
            "vpc_id": body.vpc_id,
            "subnet_name": body.subnet_name,
            "cidr_block": body.cidr.strip(),
            "availability_zone": body.az,
            "route_table_id": body.route_table_id,
        },
    )
    return create_change_request(change, request, response, idempotency_key, ctx)


def _security_group_errors(
    body: SecurityGroupValidateRequest, request: Request, ctx: ProjectContext
) -> dict[str, str]:
    with runtime_engine(request).connect() as conn:
        target_id = _require_visible_target(conn, ctx, body.target_key, "create_request")
        _find_vpc(_vpcs(conn, request, ctx, target_id, body.target_key), body.vpc_id)
        groups = selector_options(conn, ctx, target_id, "security_group")
        in_vpc = frozenset(
            str(g["identifier"]) for g in groups if _group_vpc(conn, ctx, g["id"]) == body.vpc_id
        )
    return validate_security_group(
        **body.model_dump(include={
            "group_name", "direction", "protocol", "from_port", "to_port", "cidr", "source_group_id",
            "affected_consumers",
        }),
        known_group_ids=in_vpc,
    )


def _group_vpc(conn: Connection, ctx: ProjectContext, item_id: uuid.UUID) -> str | None:
    value = conn.execute(
        select(inventory_items.c.attributes).where(
            inventory_items.c.project_id == ctx.project_id, inventory_items.c.id == item_id
        )
    ).scalar_one()
    return (value or {}).get("vpc_id")


@router.get("/targets/{target_key}/vpcs/{vpc_id}/security-groups", response_model=list[str])
def list_security_groups(
    target_key: str,
    vpc_id: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[str]:
    with runtime_engine(request).connect() as conn:
        target_id = _require_visible_target(conn, ctx, target_key, "read")
        groups = selector_options(conn, ctx, target_id, "security_group")
        return [str(g["identifier"]) for g in groups if _group_vpc(conn, ctx, g["id"]) == vpc_id]


@router.post("/security-groups/validate", response_model=SubnetValidateResponse, responses=_FIELD_ERRORS)
def validate_group(
    body: SecurityGroupValidateRequest,
    request: Request,
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> Any:
    errors = _security_group_errors(body, request, ctx)
    return _refused(errors) if errors else SubnetValidateResponse(valid=True, errors={})


@router.post("/security-groups/requests", response_model=RequestOut, status_code=201, responses=_FIELD_ERRORS)
def create_security_group_request(
    body: SecurityGroupCreateRequest,
    request: Request,
    response: Response,
    idempotency_key: IdempotencyKey,
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> Any:
    check_account_ids(body.target_key, body.summary, body.model_dump())
    errors = _security_group_errors(body, request, ctx)
    if errors:
        return _refused(errors)
    change = CreateRequestIn(
        target_key=body.target_key,
        operation="create",
        resource_type="aws_security_group",
        summary=body.summary,
        configuration=body.model_dump(exclude={"target_key", "summary"}, exclude_none=True),
    )
    return create_change_request(change, request, response, idempotency_key, ctx)
