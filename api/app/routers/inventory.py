from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.auth.identity import current_identity
from app.registry.mock_data import TARGETS, VPCS, find_target
from app.schemas.inventory import SubnetOut, TargetOut, VpcOut

# Mock registry data is still behind authentication (B.2): every caller must be identified first.
router = APIRouter(prefix="/api/v1", tags=["inventory"], dependencies=[Depends(current_identity)])


@router.get("/targets", response_model=list[TargetOut])
def list_targets() -> list[TargetOut]:
    return [TargetOut(id=t.id, label=t.label, environment=t.environment, region=t.region) for t in TARGETS]


@router.get("/targets/{target_id}/vpcs", response_model=list[VpcOut])
def list_vpcs(target_id: str) -> list[VpcOut]:
    if find_target(target_id) is None:
        raise HTTPException(status_code=404, detail="Target not found.")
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
        if v.target_id == target_id
    ]
