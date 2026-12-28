from app.domain.subnet_validation import ExistingSubnet, SubnetRequest, VpcFacts, validate_subnet
from app.registry.mock_data import VPCS

VPC = VPCS[0].facts

VALID = SubnetRequest(
    vpc_id="vpc-mock-01",
    subnet_name="pt-test-private-a",
    cidr="10.10.3.0/24",
    az="mock-az-a",
    route_table_id="rtb-mock-private",
)


def _with(**changes: str) -> SubnetRequest:
    data = VALID.__dict__ | changes
    return SubnetRequest(**data)


def test_valid_request_has_no_errors() -> None:
    assert validate_subnet(VALID, VPC) == {}


def test_t1_02_cidr_outside_vpc_range_is_rejected() -> None:
    errors = validate_subnet(_with(cidr="10.11.0.0/24"), VPC)
    assert "inside the VPC range" in errors["cidr"]


def test_t1_03_cidr_overlapping_existing_subnet_is_rejected() -> None:
    errors = validate_subnet(_with(cidr="10.10.2.128/25"), VPC)
    assert "mock-private-b" in errors["cidr"]


def test_t1_04_az_not_in_vpc_is_rejected() -> None:
    errors = validate_subnet(_with(az="mock-az-z"), VPC)
    assert "az" in errors


def test_route_table_from_another_vpc_is_rejected() -> None:
    errors = validate_subnet(_with(route_table_id="rtb-other-vpc"), VPC)
    assert "route_table_id" in errors


def test_prefix_longer_than_28_is_rejected() -> None:
    errors = validate_subnet(_with(cidr="10.10.3.0/29"), VPC)
    assert "/16 and /28" in errors["cidr"]


def test_prefix_shorter_than_16_is_rejected() -> None:
    errors = validate_subnet(_with(cidr="10.10.0.0/15"), VPC)
    assert "/16 and /28" in errors["cidr"]


def test_subnet_name_with_space_is_rejected() -> None:
    errors = validate_subnet(_with(subnet_name="bad name"), VPC)
    assert "subnet_name" in errors


def test_all_errors_are_reported_together() -> None:
    bad = _with(cidr="nope", az="mock-az-z", route_table_id="rtb-x")
    errors = validate_subnet(bad, VPC)
    assert set(errors) == {"cidr", "az", "route_table_id"}


def test_empty_vpc_has_no_clash() -> None:
    empty = VpcFacts(vpc_id="vpc-x", cidr="10.0.0.0/16", azs=("mock-az-a",), route_table_ids=("rtb-x",), subnets=())
    assert validate_subnet(_with(az="mock-az-a", route_table_id="rtb-x", cidr="10.0.1.0/24"), empty) == {}


def test_clash_names_existing_subnet() -> None:
    vpc = VpcFacts(
        vpc_id="vpc-x",
        cidr="10.0.0.0/16",
        azs=("mock-az-a",),
        route_table_ids=("rtb-x",),
        subnets=(ExistingSubnet(name="existing", cidr="10.0.1.0/24"),),
    )
    errors = validate_subnet(_with(az="mock-az-a", route_table_id="rtb-x", cidr="10.0.1.0/25"), vpc)
    assert "existing" in errors["cidr"]
