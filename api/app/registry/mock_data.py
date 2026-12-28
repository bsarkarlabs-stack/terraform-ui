"""MOCK registry data. Mirrors web/lib/mock-data.ts. Replace with the real project registry later.

No account IDs, regions or ARNs here. All IDs are fake and labelled as mock.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.subnet_validation import ExistingSubnet, VpcFacts


@dataclass(frozen=True)
class Target:
    id: str
    label: str
    environment: str
    region: str


@dataclass(frozen=True)
class MockVpc:
    facts: VpcFacts
    target_id: str
    name: str


TARGETS: tuple[Target, ...] = (
    Target(id="unified-uat", label="Unified UAT (mock)", environment="uat", region="mock-region"),
    Target(id="client-staging", label="Client staging (mock)", environment="staging", region="mock-region"),
)

VPCS: tuple[MockVpc, ...] = (
    MockVpc(
        facts=VpcFacts(
            vpc_id="vpc-mock-01",
            cidr="10.10.0.0/16",
            azs=("mock-az-a", "mock-az-b"),
            route_table_ids=("rtb-mock-private", "rtb-mock-public"),
            subnets=(
                ExistingSubnet(name="mock-public-a", cidr="10.10.1.0/24"),
                ExistingSubnet(name="mock-private-b", cidr="10.10.2.0/24"),
            ),
        ),
        target_id="unified-uat",
        name="mock-main-vpc",
    ),
)


def find_target(target_id: str) -> Target | None:
    return next((t for t in TARGETS if t.id == target_id), None)


def find_vpc(target_id: str, vpc_id: str) -> MockVpc | None:
    return next((v for v in VPCS if v.target_id == target_id and v.facts.vpc_id == vpc_id), None)
