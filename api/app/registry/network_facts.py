"""VPC facts for the network forms (D03, GAP-27): one adapter, scoped to a project target.

The facts come from that target's discovered inventory. A VPC, route table or security group is offered only when the
selector rules offer it (DEF-10: deployed by a succeeded run). Overlap is checked against every subnet the inventory
knows in the VPC, verified or not, except the ones recorded as not deployed.

GAP-27: the old mock registry is still the fixture for non-production runs (`local` and `test`). It is used only
when the target's inventory has no usable VPC. It is never used in production or any other environment.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Connection, select

from app.auth.rbac import ProjectContext
from app.config import NON_PRODUCTION_ENVS
from app.db.inventory import inventory_items
from app.domain.cidr import CidrError, parse_cidr
from app.domain.subnet_validation import ExistingSubnet, VpcFacts
from app.registry.mock_data import VPCS
from app.registry.target_vpc import TargetVpc
from app.services.inventory import selector_options


def _is_cidr(text: Any) -> bool:
    try:
        parse_cidr(str(text))
    except CidrError:
        return False
    return True


def inventory_vpcs(conn: Connection, ctx: ProjectContext, target_id: UUID, target_key: str) -> list[TargetVpc]:
    vpcs = selector_options(conn, ctx, target_id, "vpc")
    if not vpcs:
        return []
    usable_tables = {row["id"] for row in selector_options(conn, ctx, target_id, "route_table")}
    rows = conn.execute(
        select(
            inventory_items.c.id,
            inventory_items.c.resource_type,
            inventory_items.c.identifier,
            inventory_items.c.name,
            inventory_items.c.attributes,
            inventory_items.c.deployment_status,
        )
        .where(inventory_items.c.project_id == ctx.project_id, inventory_items.c.target_id == target_id)
        .order_by(inventory_items.c.identifier)
    ).all()
    attributes = {row.id: dict(row.attributes or {}) for row in rows}
    subnets = [r for r in rows if r.resource_type == "subnet" and r.deployment_status != "not_deployed"]
    # The zones seen on this target's subnets (one region per target). No zone list is discovered separately.
    azs = tuple(sorted({a for r in subnets if (a := attributes[r.id].get("availability_zone"))}))

    found: list[TargetVpc] = []
    for vpc in vpcs:
        vpc_id = str(vpc["identifier"])
        cidr = attributes.get(vpc["id"], {}).get("cidr_block")
        if not _is_cidr(cidr):
            continue  # without its range no subnet or rule can be checked, so the VPC is not offered
        found.append(
            TargetVpc(
                facts=VpcFacts(
                    vpc_id=vpc_id,
                    cidr=str(cidr),
                    azs=azs,
                    route_table_ids=tuple(
                        r.identifier
                        for r in rows
                        if r.id in usable_tables and attributes[r.id].get("vpc_id") == vpc_id
                    ),
                    subnets=tuple(
                        ExistingSubnet(name=r.name or r.identifier, cidr=str(attributes[r.id]["cidr_block"]))
                        for r in subnets
                        if attributes[r.id].get("vpc_id") == vpc_id and _is_cidr(attributes[r.id].get("cidr_block"))
                    ),
                ),
                target_id=target_key,
                name=str(vpc["name"] or vpc_id),
            )
        )
    return found


def target_vpcs(
    conn: Connection, ctx: ProjectContext, target_id: UUID, target_key: str, app_env: str
) -> list[TargetVpc]:
    found = inventory_vpcs(conn, ctx, target_id, target_key)
    if found or app_env not in NON_PRODUCTION_ENVS:
        return found
    return [v for v in VPCS if v.target_id == target_key]
