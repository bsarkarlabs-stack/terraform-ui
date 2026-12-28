"""Subnet request rules. Pure functions. Mirrors web/lib/subnet-validation.ts.

These rules are enforced here on the server. The browser runs the same checks for live feedback only.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.cidr import CidrError, contains, overlaps, parse_cidr

_SUBNET_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{2,62}")


@dataclass(frozen=True)
class SubnetRequest:
    vpc_id: str
    subnet_name: str
    cidr: str
    az: str
    route_table_id: str


@dataclass(frozen=True)
class ExistingSubnet:
    name: str
    cidr: str


@dataclass(frozen=True)
class VpcFacts:
    """What the server knows about one VPC after resolving it from the registry."""

    vpc_id: str
    cidr: str
    azs: tuple[str, ...]
    route_table_ids: tuple[str, ...]
    subnets: Sequence[ExistingSubnet]


def validate_subnet(request: SubnetRequest, vpc: VpcFacts) -> dict[str, str]:
    """Return field errors. An empty dict means the request is valid."""
    errors: dict[str, str] = {}

    if _SUBNET_NAME.fullmatch(request.subnet_name) is None:
        errors["subnet_name"] = "3 to 63 letters, digits, '-' or '_'; must start with a letter or digit."

    try:
        cidr = parse_cidr(request.cidr)
    except CidrError as exc:
        errors["cidr"] = str(exc)
    else:
        vpc_cidr = parse_cidr(vpc.cidr)
        if not 16 <= cidr.prefix <= 28:
            errors["cidr"] = "Subnet prefix must be between /16 and /28."
        elif not contains(vpc_cidr, cidr):
            errors["cidr"] = f"Subnet must be inside the VPC range {vpc.cidr}."
        else:
            clash = next((s for s in vpc.subnets if overlaps(parse_cidr(s.cidr), cidr)), None)
            if clash is not None:
                errors["cidr"] = f"Overlaps existing subnet {clash.name} ({clash.cidr})."

    if request.az not in vpc.azs:
        errors["az"] = "Availability zone is not in this VPC's region."
    if request.route_table_id not in vpc.route_table_ids:
        errors["route_table_id"] = "Route table does not belong to this VPC."

    return errors
