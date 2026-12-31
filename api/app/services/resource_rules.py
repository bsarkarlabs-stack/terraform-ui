"""Subnet and security-group rules of the shared request service (master 13.2, 17.1).

create_request calls this for every origin, so the portal, the REST API and Cursor MCP get the same refusals. The rule
functions are the ones the network forms use (domain/subnet_validation.py, registry/security_group_rules.py), with the
same VPC facts (registry/network_facts.py).

- Security group (create and modify): always fail closed. Only the form's fields are accepted, so a rule cannot be
  hidden in another key, and the VPC must be one of the target's.
- Subnet (create): every form field is required and checked against the VPC. The one exception is a non-production
  APP_ENV (local or test) for a target with no VPC facts at all (no usable inventory and no local fixture): nothing
  exists to check against. In any other environment such a request is refused.
- Subnet (modify): a supplied CIDR, zone, route table or name is checked against the same VPC facts. Fields the
  caller left out are not required, so a configuration-only change can send only the CIDR.
"""

from __future__ import annotations

import os
import re
import uuid
from types import SimpleNamespace
from typing import Any, cast

from fastapi import HTTPException
from sqlalchemy import Connection, select

from app.auth.rbac import ProjectContext
from app.config import NON_PRODUCTION_ENVS
from app.db.inventory import inventory_items
from app.domain.cidr import CidrError, contains, overlaps, parse_cidr
from app.domain.subnet_validation import SubnetRequest, validate_subnet
from app.registry.network_facts import target_vpcs
from app.registry.security_group_rules import validate_security_group
from app.registry.target_vpc import TargetVpc
from app.services.inventory import selector_options

SUBNET_FIELDS = ("vpc_id", "subnet_name", "cidr_block", "availability_zone", "route_table_id")
_GROUP_TEXT = ("group_name", "direction", "protocol", "affected_consumers")
_GROUP_OPTIONAL_TEXT = ("cidr", "source_group_id")
_GROUP_PORTS = ("from_port", "to_port")
SECURITY_GROUP_FIELDS = ("vpc_id", *_GROUP_TEXT, *_GROUP_OPTIONAL_TEXT, *_GROUP_PORTS)
# Added by the service itself to a modify (requests_db._modify_configuration); not a caller's rule field.
_MODIFY_KEYS = frozenset({"resource_reference", "reference_verified"})
_NO_VPC = "VPC not found for this target."
_SUBNET_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{2,62}")


def _refuse(errors: dict[str, str]) -> None:
    if errors:
        text = "; ".join(f"{field}: {message}" for field, message in sorted(errors.items()))
        raise HTTPException(status_code=400, detail=f"configuration refused: {text}")


def _unknown_keys(configuration: dict[str, Any], allowed: tuple[str, ...]) -> None:
    if set(configuration) - set(allowed):
        # The key names are caller input, so they are not echoed.
        _refuse({"configuration": f"Only these fields are accepted: {', '.join(allowed)}."})


def _text(configuration: dict[str, Any], key: str) -> str:
    value = configuration.get(key)
    return value if isinstance(value, str) else ""


def _group_ids(conn: Connection, ctx: ProjectContext, target_id: uuid.UUID, vpc_id: str) -> frozenset[str]:
    """The identifiers of the target's security groups that are in this VPC."""
    found = set()
    for group in selector_options(conn, ctx, target_id, "security_group"):
        attributes = conn.execute(
            select(inventory_items.c.attributes).where(
                inventory_items.c.project_id == ctx.project_id, inventory_items.c.id == group["id"]
            )
        ).scalar_one()
        if (attributes or {}).get("vpc_id") == vpc_id:
            found.add(str(group["identifier"]))
    return frozenset(found)


def _find(vpcs: list[TargetVpc], vpc_id: str) -> TargetVpc | None:
    return next((vpc for vpc in vpcs if vpc.facts.vpc_id == vpc_id), None)


def _subnet_modify_errors(rules: dict[str, Any], vpc: TargetVpc) -> dict[str, str]:
    """Check only the subnet fields the modify supplied, with the same CIDR, zone and route-table rules as create."""
    errors: dict[str, str] = {}
    if "subnet_name" in rules and _SUBNET_NAME.fullmatch(_text(rules, "subnet_name")) is None:
        errors["subnet_name"] = "3 to 63 letters, digits, '-' or '_'; must start with a letter or digit."
    if "cidr_block" in rules:
        try:
            cidr = parse_cidr(_text(rules, "cidr_block"))
        except CidrError as exc:
            errors["cidr"] = str(exc)
        else:
            vpc_cidr = parse_cidr(vpc.facts.cidr)
            if not 16 <= cidr.prefix <= 28:
                errors["cidr"] = "Subnet prefix must be between /16 and /28."
            elif not contains(vpc_cidr, cidr):
                errors["cidr"] = f"Subnet must be inside the VPC range {vpc.facts.cidr}."
            else:
                clash = next((s for s in vpc.facts.subnets if overlaps(parse_cidr(s.cidr), cidr)), None)
                if clash is not None:
                    errors["cidr"] = f"Overlaps existing subnet {clash.name} ({clash.cidr})."
    if "availability_zone" in rules and _text(rules, "availability_zone") not in vpc.facts.azs:
        errors["az"] = "Availability zone is not in this VPC's region."
    if "route_table_id" in rules and _text(rules, "route_table_id") not in vpc.facts.route_table_ids:
        errors["route_table_id"] = "Route table does not belong to this VPC."
    return errors


def check_resource_rules(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    target_id: uuid.UUID,
    target_key: str,
    operation: str,
    resource_type: str,
    configuration: dict[str, Any],
) -> None:
    """Raise 400 with the field errors when a subnet or security-group configuration breaks its rules."""
    is_group = resource_type == "aws_security_group"
    is_subnet = resource_type == "aws_subnet" and operation in ("create", "modify")
    if not is_group and not is_subnet:
        return
    app_env = os.environ.get("APP_ENV", "production")
    non_production = app_env in NON_PRODUCTION_ENVS
    # The facts are read by project only; this service has no user context for an agent caller.
    ctx = cast(ProjectContext, SimpleNamespace(project_id=project_id))
    # The fixture VPC (GAP-27) stands in for inventory outside production only. The adapter decides that from app_env.
    vpcs = target_vpcs(conn, ctx, target_id, target_key, app_env)
    vpc = _find(vpcs, _text(configuration, "vpc_id"))

    if not is_group:
        if not vpcs and non_production:
            return
        rules = {
            key: value for key, value in configuration.items() if operation != "modify" or key not in _MODIFY_KEYS
        }
        _unknown_keys(rules, SUBNET_FIELDS)
        if operation == "modify" and vpc is None and len(vpcs) == 1 and "vpc_id" not in rules:
            vpc = vpcs[0]
        if vpc is None:
            _refuse({"vpc_id": _NO_VPC})
            return
        if operation == "modify":
            _refuse(_subnet_modify_errors(rules, vpc))
            return
        _refuse(
            validate_subnet(
                SubnetRequest(
                    vpc_id=vpc.facts.vpc_id,
                    subnet_name=_text(rules, "subnet_name"),
                    cidr=_text(rules, "cidr_block"),
                    az=_text(rules, "availability_zone"),
                    route_table_id=_text(rules, "route_table_id"),
                ),
                vpc.facts,
            )
        )
        return

    rules = {key: value for key, value in configuration.items() if operation != "modify" or key not in _MODIFY_KEYS}
    _unknown_keys(rules, SECURITY_GROUP_FIELDS)
    wrong = {
        key: "Must be text."
        for key in ("vpc_id", *_GROUP_TEXT, *_GROUP_OPTIONAL_TEXT)
        if rules.get(key) is not None and not isinstance(rules[key], str)
    }
    wrong |= {
        key: "Must be a whole number."
        for key in _GROUP_PORTS
        if rules.get(key) is not None and type(rules[key]) is not int
    }
    _refuse(wrong)
    if vpc is None:
        _refuse({"vpc_id": _NO_VPC})
        return
    _refuse(
        validate_security_group(
            group_name=_text(rules, "group_name"),
            direction=_text(rules, "direction"),
            protocol=_text(rules, "protocol"),
            from_port=rules.get("from_port"),
            to_port=rules.get("to_port"),
            cidr=rules.get("cidr"),
            source_group_id=rules.get("source_group_id"),
            affected_consumers=_text(rules, "affected_consumers"),
            known_group_ids=_group_ids(conn, ctx, target_id, vpc.facts.vpc_id),
        )
    )
