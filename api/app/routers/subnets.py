from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from app.auth.identity import current_identity
from app.domain.subnet_validation import SubnetRequest, validate_subnet
from app.registry.mock_data import find_target, find_vpc
from app.schemas.subnet import SubnetValidateRequest, SubnetValidateResponse

router = APIRouter(prefix="/api/v1/subnets", tags=["subnets"], dependencies=[Depends(current_identity)])


@router.post(
    "/validate",
    response_model=SubnetValidateResponse,
    responses={400: {"model": SubnetValidateResponse, "description": "Field errors; nothing is created."}},
)
def validate(body: SubnetValidateRequest) -> Any:
    # Target and VPC come from the server-side registry. The browser never supplies account or region data.
    if find_target(body.target_id) is None:
        raise HTTPException(status_code=404, detail="Target not found.")
    vpc = find_vpc(body.target_id, body.vpc_id)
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
