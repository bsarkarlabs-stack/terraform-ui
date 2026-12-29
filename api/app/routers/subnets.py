"""Subnet VPC lookup and subnet validation, inside one project (C9-1, B.2, B.8).

Both routes are project-scoped: the caller must be a member, and the target must be one of this project's targets
that the caller may see. A target the caller cannot see is answered with 404, the same as a target that does not
exist, so the route never confirms another project's data. The VPC facts come from the server-side registry; the
browser never supplies account or region data.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Connection, select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project, visible_target_ids
from app.db.schema import targets
from app.domain.subnet_validation import SubnetRequest, validate_subnet
from app.registry.mock_data import VPCS, find_target, find_vpc
from app.schemas.inventory import SubnetOut, VpcOut
from app.schemas.subnet import SubnetValidateRequest, SubnetValidateResponse

router = APIRouter(prefix="/api/v1/projects/{slug}", tags=["subnets"])


def _require_visible_target(conn: Connection, ctx: ProjectContext, target_key: str, permission: str) -> None:
    row = conn.execute(
        select(targets.c.id).where(targets.c.project_id == ctx.project_id, targets.c.key == target_key)
    ).first()
    visible = visible_target_ids(conn, ctx, permission)
    if row is None or (visible is not None and row.id not in visible):
        raise HTTPException(status_code=404, detail="Target not found.")


@router.get("/targets/{target_key}/vpcs", response_model=list[VpcOut])
def list_vpcs(
    target_key: str,
    request: Request,
    ctx: ProjectContext = Depends(require_project("read")),
) -> list[VpcOut]:
    with runtime_engine(request).connect() as conn:
        _require_visible_target(conn, ctx, target_key, "read")
    if find_target(target_key) is None:
        return []  # a project target with no registry data has no VPCs to offer
    return [
        VpcOut(
            id=v.facts.vpc_id,
            name=v.name,
            cidr=v.facts.cidr,
            azs=list(v.facts.azs),
            route_tables=list(v.facts.route_table_ids),
            subnets=[SubnetOut(name=s.name, cidr=s.cidr) for s in v.facts.subnets],
        )
        for v in VPCS
        if v.target_id == target_key
    ]


@router.post(
    "/subnets/validate",
    response_model=SubnetValidateResponse,
    responses={400: {"model": SubnetValidateResponse, "description": "Field errors; nothing is created."}},
)
def validate(
    body: SubnetValidateRequest,
    request: Request,
    ctx: ProjectContext = Depends(require_project("create_request")),
) -> Any:
    with runtime_engine(request).connect() as conn:
        _require_visible_target(conn, ctx, body.target_key, "create_request")
    vpc = find_vpc(body.target_key, body.vpc_id)
    if vpc is None:
        raise HTTPException(status_code=404, detail="VPC not found for this target.")

    errors = validate_subnet(
        SubnetRequest(
            vpc_id=body.vpc_id,
            subnet_name=body.subnet_name,
            cidr=body.cidr,
            az=body.az,
            route_table_id=body.route_table_id,
        ),
        vpc.facts,
    )
    if errors:
        # Invalid input: 400 with field errors. Nothing is stored (this endpoint only validates).
        return JSONResponse(status_code=400, content={"valid": False, "errors": errors})
    return SubnetValidateResponse(valid=True, errors={})
