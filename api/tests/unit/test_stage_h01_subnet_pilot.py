"""Stage H, H01: private subnet pilot on the synthetic Unified UAT network (T-H01).

Facts come from the dummy registry (app.registry.mock_data), never from a client account. Each positive case
expects exactly one addition and nothing else. Each negative case expects field errors and no plan.
"""

from __future__ import annotations

import pytest

from app.domain.subnet_validation import SubnetRequest
from app.registry.mock_data import VPCS
from app.services.subnet_pilot import PILOT_RESOURCE_TYPE, plan_private_subnet

UAT_VPC = next(v for v in VPCS if v.target_id == "unified-uat").facts


def _request(**overrides: str) -> SubnetRequest:
    values = {
        "vpc_id": "vpc-mock-01",
        "subnet_name": "pt-test-private-a",
        "cidr": "10.10.3.0/24",
        "az": "mock-az-a",
        "route_table_id": "rtb-mock-private",
    }
    values.update(overrides)
    return SubnetRequest(**values)


def test_positive_private_subnet_plans_exactly_one_addition() -> None:
    outcome = plan_private_subnet(_request(), UAT_VPC)
    assert outcome.errors == {}
    assert outcome.plan is not None
    assert outcome.plan.resource_type == PILOT_RESOURCE_TYPE == "aws_subnet"
    plan = outcome.plan
    assert (plan.additions, plan.replacements, plan.updates, plan.destroys) == (1, 0, 0, 0)
    assert outcome.plan.summary() == "1 addition: aws_subnet. 0 replacements, 0 updates, 0 destroys."


def test_positive_second_availability_zone_and_route_table_are_accepted() -> None:
    request = _request(cidr="10.10.4.0/24", az="mock-az-b", route_table_id="rtb-mock-public")
    outcome = plan_private_subnet(request, UAT_VPC)
    assert outcome.errors == {}
    assert outcome.plan is not None and outcome.plan.additions == 1


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"cidr": "10.11.3.0/24"}, "cidr"),  # outside the VPC range
        ({"cidr": "10.10.1.0/24"}, "cidr"),  # overlaps mock-public-a
        ({"cidr": "10.10.3.0/15"}, "cidr"),  # prefix shorter than /16
        ({"cidr": "10.10.3.0/29"}, "cidr"),  # prefix longer than /28
        ({"cidr": "not-a-cidr"}, "cidr"),
        ({"az": "eu-west-2z"}, "az"),  # zone not in this VPC
        ({"route_table_id": "rtb-other-vpc"}, "route_table_id"),  # route table not in this VPC
        ({"subnet_name": "bad name"}, "subnet_name"),
    ],
)
def test_negative_each_check_refuses_with_a_field_error_and_no_plan(override: dict[str, str], field: str) -> None:
    outcome = plan_private_subnet(_request(**override), UAT_VPC)
    assert outcome.plan is None
    assert field in outcome.errors


def test_negative_all_failures_are_reported_together_with_no_plan() -> None:
    outcome = plan_private_subnet(_request(cidr="10.11.3.0/24", az="x", route_table_id="rtb-x"), UAT_VPC)
    assert outcome.plan is None
    assert {"cidr", "az", "route_table_id"} <= set(outcome.errors)
