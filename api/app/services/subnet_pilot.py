"""Pilot plan for one private subnet request (H01). Pure: no database, no network.

The pilot runs on the synthetic Unified UAT network (dummy facts, see app.registry.mock_data). A request is only
planned when the subnet rules accept it. An accepted request must change exactly one thing: one aws_subnet addition.
No existing subnet, route table or VPC is replaced, updated or destroyed by it.

The fixed stack template sets map_public_ip_on_launch to false, which is what makes the subnet private. The
discovery data does not say whether a route table reaches an internet gateway, so the route-table check here is
membership in the VPC only. This is stated, not inferred.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.subnet_validation import SubnetRequest, VpcFacts, validate_subnet

PILOT_RESOURCE_TYPE = "aws_subnet"


@dataclass(frozen=True)
class PilotPlan:
    resource_type: str
    additions: int
    replacements: int
    updates: int
    destroys: int

    def summary(self) -> str:
        return (
            f"{self.additions} addition: {self.resource_type}. "
            f"{self.replacements} replacements, {self.updates} updates, {self.destroys} destroys."
        )


@dataclass(frozen=True)
class PilotOutcome:
    """Either a plan for an accepted request, or the field errors that refuse it. Never both."""

    plan: PilotPlan | None
    errors: dict[str, str]


def plan_private_subnet(request: SubnetRequest, vpc: VpcFacts) -> PilotOutcome:
    errors = validate_subnet(request, vpc)
    if errors:
        return PilotOutcome(plan=None, errors=errors)
    return PilotOutcome(
        plan=PilotPlan(resource_type=PILOT_RESOURCE_TYPE, additions=1, replacements=0, updates=0, destroys=0),
        errors={},
    )
