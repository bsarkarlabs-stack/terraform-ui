"""Unit tests for read-only AWS discovery (phase 02d, D.2). moto fixtures only: no account, no network, no database.

Test setup writes (creating the fixture resources) use a plain boto3 client against moto. Discovery code only ever
receives clients from create_read_only_client. Where moto does not paginate (EC2 describes return everything in one
page), scripted responses are returned through botocore's before-call event, so the collector's own pagination loop
and error handling still run unchanged.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator, Mapping
from types import SimpleNamespace
from typing import Any

import pytest
from moto import mock_aws

from app.integrations.aws_discovery import (
    ALLOWED_OPERATIONS,
    ALLOWED_RESOURCE_TYPES,
    AwsCredentials,
    DiscoveredItem,
    DiscoveryConfigError,
    NotConfiguredRoleResolver,
    ReadOnlyViolationError,
    collector_operations,
    create_read_only_client,
    create_session,
    discover_aws_inventory,
    is_allowlisted_operation,
)
from app.integrations.interfaces import NotConfiguredError

REGION = "us-east-1"
ROLE_REF = "sbe-discovery-read"
AMI_PATTERN = "sbe-*"
FAKE_ACCESS_KEY_ID = "FAKE_KEY_FOR_TEST"
PLACEHOLDER_CREDENTIAL = "FAKE_TOKEN_FOR_TEST"


class _StaticResolver:
    """Test double for the role resolver. Returns fake credentials; nothing is read from the environment."""

    def resolve(self, read_role_ref: str) -> AwsCredentials:
        assert read_role_ref == ROLE_REF
        return AwsCredentials(access_key_id=FAKE_ACCESS_KEY_ID, secret_access_key=PLACEHOLDER_CREDENTIAL)


@pytest.fixture
def aws_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", os.devnull)
    monkeypatch.setenv("AWS_CONFIG_FILE", os.devnull)
    with mock_aws():
        yield


@pytest.fixture
def session(aws_env: None) -> Any:
    return create_session(_StaticResolver(), ROLE_REF, REGION)


@pytest.fixture
def fixture_resources(session: Any) -> dict[str, str]:
    """Create one of each allowlisted resource in moto. Extra tags and user data are set on purpose (T-D2-05)."""
    ec2 = session.client("ec2", region_name=REGION)
    iam = session.client("iam", region_name=REGION)
    vpc_id = ec2.create_vpc(
        CidrBlock="10.20.0.0/16",
        TagSpecifications=[
            {
                "ResourceType": "vpc",
                "Tags": [{"Key": "Name", "Value": "sbe-net"}, {"Key": "Owner", "Value": "owner-tag-test-value"}],
            }
        ],
    )["Vpc"]["VpcId"]
    subnet_id = ec2.create_subnet(
        VpcId=vpc_id,
        CidrBlock="10.20.1.0/24",
        AvailabilityZone=f"{REGION}a",
        TagSpecifications=[{"ResourceType": "subnet", "Tags": [{"Key": "Name", "Value": "sbe-private-a"}]}],
    )["Subnet"]["SubnetId"]
    sg_id = ec2.create_security_group(GroupName="sbe-web", Description="test group", VpcId=vpc_id)["GroupId"]
    rtb_id = ec2.create_route_table(
        VpcId=vpc_id,
        TagSpecifications=[{"ResourceType": "route-table", "Tags": [{"Key": "Name", "Value": "sbe-rt"}]}],
    )["RouteTable"]["RouteTableId"]
    ami_id = ec2.register_image(
        Name="sbe-app-2026",
        RootDeviceName="/dev/sda1",
        VirtualizationType="hvm",
        BlockDeviceMappings=[{"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 8}}],
    )["ImageId"]
    ec2.register_image(
        Name="other-team-image",
        RootDeviceName="/dev/sda1",
        VirtualizationType="hvm",
        BlockDeviceMappings=[{"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 8}}],
    )
    instance_id = ec2.run_instances(
        ImageId=ami_id,
        MinCount=1,
        MaxCount=1,
        SubnetId=subnet_id,
        UserData="user-data-test-value",
        TagSpecifications=[
            {
                "ResourceType": "instance",
                "Tags": [{"Key": "Name", "Value": "web-1"}, {"Key": "Owner", "Value": "owner-tag-test-value"}],
            }
        ],
    )["Instances"][0]["InstanceId"]
    iam.create_role(
        RoleName="sbe-app-role",
        AssumeRolePolicyDocument=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {"Effect": "Allow", "Principal": {"Service": "ec2.amazonaws.com"}, "Action": "sts:AssumeRole"}
                ],
            }
        ),
    )
    iam.create_instance_profile(
        InstanceProfileName="sbe-app-profile",
        Tags=[{"Key": "Owner", "Value": "owner-tag-test-value"}],
    )
    iam.add_role_to_instance_profile(InstanceProfileName="sbe-app-profile", RoleName="sbe-app-role")
    return {
        "vpc": vpc_id,
        "subnet": subnet_id,
        "security_group": sg_id,
        "route_table": rtb_id,
        "ami": ami_id,
        "instance": instance_id,
    }


def _items_by_type(items: tuple[DiscoveredItem, ...]) -> dict[str, dict[str, DiscoveredItem]]:
    grouped: dict[str, dict[str, DiscoveredItem]] = {}
    for item in items:
        grouped.setdefault(item.resource_type, {})[item.identifier] = item
    return grouped


class _Scripted:
    """Answers one operation through the botocore before-call event. Each step is a page or an error code."""

    def __init__(self, steps: list[tuple[str, Any]]) -> None:
        self._steps = steps
        self.calls = 0

    def __call__(self, model: Any, **_kwargs: Any) -> tuple[Any, dict[str, Any]]:
        step_kind, payload = self._steps[min(self.calls, len(self._steps) - 1)]
        self.calls += 1
        if step_kind == "page":
            return SimpleNamespace(status_code=200), payload
        error = {"Error": {"Code": payload, "Message": "scripted test response"}, "ResponseMetadata": {}}
        return SimpleNamespace(status_code=403), error


def _subnet(identifier: str, cidr: str) -> dict[str, str]:
    return {
        "SubnetId": identifier,
        "VpcId": "vpc-0123456789abcdef0",
        "CidrBlock": cidr,
        "AvailabilityZone": "us-east-1a",
    }


# ---------------------------------------------------------------------------------------------------------------------
# D2-2: read-only guard. Explicit per-service allowlist, deny by default. No operation is allowed by name prefix.


class _SendCounter:
    """Counts requests that reach the wire (botocore before-send). A refused call must never increment it."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    def __call__(self, **kwargs: Any) -> None:
        # botocore emits before-send with the event name (before-send.<service>.<Operation>) and the request.
        self.sent.append(str(kwargs["event_name"]).removeprefix("before-send."))


def _guarded_client(session: Any, service: str) -> tuple[Any, _SendCounter]:
    client = create_read_only_client(session, service, REGION)
    sent = _SendCounter()
    client.meta.events.register("before-send.*.*", sent)
    return client, sent


def _call_api(client: Any, api_operation: str, params: Mapping[str, Any]) -> Any:
    """Call a botocore operation by its CamelCase AWS name, through the client's public method."""
    method_name = next(name for name, api in client.meta.method_to_api_mapping.items() if api == api_operation)
    return getattr(client, method_name)(**params)


@pytest.mark.parametrize(
    ("service", "operation"), [("ec2", "DescribeVpcs"), ("ec2", "DescribeInstances"), ("iam", "ListInstanceProfiles")]
)
def test_allowlisted_pairs_are_allowed(service: str, operation: str) -> None:
    assert is_allowlisted_operation(service, operation)


@pytest.mark.parametrize(
    ("service", "operation"),
    [
        ("ec2", "CreateVpc"),
        ("ec2", "RunInstances"),
        ("ec2", "TerminateInstances"),
        ("ec2", "AuthorizeSecurityGroupIngress"),
        ("ec2", "describeVpcs"),
        ("ec2", "DescribeVpc"),
        ("iam", "DescribeVpcs"),
        ("iam", "DeleteRole"),
        ("s3", "ListBuckets"),
        ("sts", "GetCallerIdentity"),
    ],
)
def test_everything_not_on_the_allowlist_is_refused_by_default(service: str, operation: str) -> None:
    assert not is_allowlisted_operation(service, operation)


def test_T_D2_02_non_allowlisted_operation_is_refused_before_it_is_sent(
    session: Any, fixture_resources: dict[str, str]
) -> None:
    ec2, sent = _guarded_client(session, "ec2")
    vpcs_before = len(ec2.describe_vpcs()["Vpcs"])
    sent.sent.clear()

    with pytest.raises(ReadOnlyViolationError, match="ec2.CreateVpc"):
        ec2.create_vpc(CidrBlock="10.30.0.0/16")
    with pytest.raises(ReadOnlyViolationError, match="ec2.TerminateInstances"):
        ec2.terminate_instances(InstanceIds=[fixture_resources["instance"]])
    with pytest.raises(ReadOnlyViolationError, match="ec2.DescribeVolumes"):
        ec2.describe_volumes()
    with pytest.raises(ReadOnlyViolationError, match="ec2.DescribeInstanceAttribute"):
        ec2.describe_instance_attribute(InstanceId=fixture_resources["instance"], Attribute="userData")

    assert sent.sent == [], "a refused call must never reach the wire"
    assert len(ec2.describe_vpcs()["Vpcs"]) == vpcs_before
    states = ec2.describe_instances()["Reservations"][0]["Instances"][0]["State"]["Name"]
    assert states == "running"


def test_T_D2_02_guard_refuses_an_iam_write_and_allows_the_allowlisted_read(session: Any) -> None:
    iam, sent = _guarded_client(session, "iam")
    with pytest.raises(ReadOnlyViolationError, match="iam.CreateInstanceProfile"):
        iam.create_instance_profile(InstanceProfileName="sbe-never-created")
    assert sent.sent == []
    assert iam.list_instance_profiles()["InstanceProfiles"] == []
    assert len(sent.sent) == 1
    assert sent.sent[0].endswith(".ListInstanceProfiles")


def test_T_D2_02_unknown_service_is_refused_by_default(session: Any) -> None:
    sts, sent = _guarded_client(session, "sts")
    with pytest.raises(ReadOnlyViolationError, match="sts.GetCallerIdentity"):
        sts.get_caller_identity()
    assert sent.sent == []


# Operations whose names start with Get or List (or Describe) and that are still not on the allowlist. Each one is
# refused before it is sent. The prefix alone never allows a call (T-D2-06).
PREFIX_MATCHED_NOT_ALLOWLISTED = [
    pytest.param("ec2", "GetPasswordData", {"InstanceId": "i-0fake0001"}, id="ec2-GetPasswordData"),
    pytest.param("ec2", "GetConsoleOutput", {"InstanceId": "i-0fake0001"}, id="ec2-GetConsoleOutput"),
    pytest.param("iam", "ListAccessKeys", {}, id="iam-ListAccessKeys"),
    pytest.param("iam", "ListRoles", {}, id="iam-ListRoles"),
    pytest.param("iam", "GetLoginProfile", {"UserName": "fake-user"}, id="iam-GetLoginProfile"),
    pytest.param("iam", "GetRole", {"RoleName": "sbe-app-role"}, id="iam-GetRole"),
    pytest.param("s3", "ListObjectsV2", {"Bucket": "sbe-fake-bucket"}, id="s3-ListObjectsV2"),
    pytest.param("sts", "GetCallerIdentity", {}, id="sts-GetCallerIdentity"),
]


@pytest.mark.parametrize(("service", "operation", "params"), PREFIX_MATCHED_NOT_ALLOWLISTED)
def test_T_D2_06_get_or_list_operation_outside_the_allowlist_is_refused(
    session: Any, service: str, operation: str, params: Mapping[str, Any]
) -> None:
    assert operation.startswith(("Get", "List"))
    client, sent = _guarded_client(session, service)

    with pytest.raises(ReadOnlyViolationError, match=f"{service}.{operation} is not on the discovery allowlist"):
        _call_api(client, operation, params)

    assert sent.sent == []


# T-D2-07: sensitive reads. Each one is refused by the allowlist, and the call never reaches the wire.
SENSITIVE_READS = [
    pytest.param(
        "secretsmanager", "GetSecretValue", {"SecretId": "sbe-fake-secret"}, id="secretsmanager-GetSecretValue"
    ),
    pytest.param("ssm", "GetParameter", {"Name": "/sbe/fake", "WithDecryption": True}, id="ssm-GetParameter"),
    pytest.param("ssm", "GetParameters", {"Names": ["/sbe/fake"], "WithDecryption": True}, id="ssm-GetParameters"),
    pytest.param("ssm", "GetParametersByPath", {"Path": "/sbe/", "WithDecryption": True}, id="ssm-GetParametersByPath"),
    pytest.param("s3", "GetObject", {"Bucket": "sbe-fake-bucket", "Key": "fake.txt"}, id="s3-GetObject"),
    pytest.param(
        "s3",
        "SelectObjectContent",
        {
            "Bucket": "sbe-fake-bucket",
            "Key": "fake.txt",
            "Expression": "SELECT * FROM S3Object",
            "ExpressionType": "SQL",
            "InputSerialization": {"JSON": {"Type": "LINES"}},
            "OutputSerialization": {"JSON": {}},
        },
        id="s3-SelectObjectContent",
    ),
    pytest.param("kms", "Decrypt", {"CiphertextBlob": b"FAKE_CIPHERTEXT_FOR_TEST"}, id="kms-Decrypt"),
]


@pytest.mark.parametrize(("service", "operation", "params"), SENSITIVE_READS)
def test_T_D2_07_sensitive_read_is_refused_and_never_sent(
    session: Any, service: str, operation: str, params: Mapping[str, Any]
) -> None:
    client, sent = _guarded_client(session, service)

    with pytest.raises(ReadOnlyViolationError, match=f"{service}.{operation} is not on the discovery allowlist"):
        _call_api(client, operation, params)

    assert sent.sent == [], f"{service}.{operation} must never be sent"
    assert not is_allowlisted_operation(service, operation)


def test_T_D2_07_sensitive_reads_are_not_on_any_allowlist() -> None:
    sensitive = {(p.values[0], p.values[1]) for p in SENSITIVE_READS}
    assert sensitive.isdisjoint({(svc, op) for svc, ops in ALLOWED_OPERATIONS.items() for op in ops})


# T-D2-08: the allowlist has no dead entries and no unlisted collector call.
def test_T_D2_08_every_allowlisted_operation_is_used_by_a_collector(session: Any) -> None:
    allowlisted = {(service, op) for service, ops in ALLOWED_OPERATIONS.items() for op in ops}
    assert collector_operations() == allowlisted

    for service, operation in allowlisted:
        client = session.client(service, region_name=REGION)
        assert operation in client.meta.service_model.operation_names, f"{service}.{operation} is not a real operation"


def test_T_D2_08_a_discovery_run_calls_exactly_the_allowlisted_operations(session: Any) -> None:
    seen: list[tuple[str, str]] = []

    def record(model: Any, **_kwargs: Any) -> None:
        seen.append((str(model.service_model.service_name), str(model.name)))

    session.events.register("before-call.*.*", record)
    discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)

    # The instance type catalog (DescribeInstanceTypes) is read by its own collector, never by a discovery run.
    allowlisted = {(service, op) for service, ops in ALLOWED_OPERATIONS.items() for op in ops}
    assert set(seen) == allowlisted - {("ec2", "DescribeInstanceTypes")}


# ---------------------------------------------------------------------------------------------------------------------
# D2-1: session factory and role resolution


def test_role_resolution_is_not_configured_until_the_owner_approves(aws_env: None) -> None:
    with pytest.raises(NotConfiguredError):
        create_session(NotConfiguredRoleResolver(), ROLE_REF, REGION)


def test_session_uses_the_region_label(session: Any) -> None:
    assert session.region_name == REGION


@pytest.mark.parametrize("region", ["", "US-EAST-1", "us-east", "us-east-1; rm"])
def test_malformed_region_label_is_refused(aws_env: None, region: str) -> None:
    with pytest.raises(DiscoveryConfigError):
        create_session(_StaticResolver(), ROLE_REF, region)


@pytest.mark.parametrize(
    "role_ref",
    ["", "scheme:with-colon", "role/with-slash", "role-" + "1" * 12],
)
def test_role_reference_that_looks_like_an_arn_or_account_id_is_refused(aws_env: None, role_ref: str) -> None:
    with pytest.raises(DiscoveryConfigError):
        create_session(_StaticResolver(), role_ref, REGION)


# ---------------------------------------------------------------------------------------------------------------------
# D2-3 and T-D2-01: collectors return the fixture resources


def test_T_D2_01_collectors_return_the_fixture_resources(session: Any, fixture_resources: dict[str, str]) -> None:
    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)

    assert result.status == "succeeded"
    assert result.error_code is None
    assert all(outcome.complete for outcome in result.outcomes)
    grouped = _items_by_type(result.items)

    vpc = grouped["vpc"][fixture_resources["vpc"]]
    assert vpc.name == "sbe-net"
    assert vpc.attributes == {"cidr_block": "10.20.0.0/16"}
    assert vpc.status == "unmanaged"

    subnet = grouped["subnet"][fixture_resources["subnet"]]
    assert subnet.name == "sbe-private-a"
    assert subnet.attributes == {
        "vpc_id": fixture_resources["vpc"],
        "cidr_block": "10.20.1.0/24",
        "availability_zone": f"{REGION}a",
    }

    assert fixture_resources["route_table"] in grouped["route_table"]
    assert grouped["route_table"][fixture_resources["route_table"]].name == "sbe-rt"
    assert fixture_resources["security_group"] in grouped["security_group"]
    assert grouped["security_group"][fixture_resources["security_group"]].name == "sbe-web"
    assert grouped["security_group"][fixture_resources["security_group"]].attributes == {
        "vpc_id": fixture_resources["vpc"]
    }

    assert list(grouped["ami"]) == [fixture_resources["ami"]]
    assert grouped["ami"][fixture_resources["ami"]].name == "sbe-app-2026"

    instance = grouped["instance"][fixture_resources["instance"]]
    assert instance.name == "web-1"
    assert instance.attributes == {}

    profile = grouped["instance_profile"]["sbe-app-profile"]
    assert profile.attributes == {"role_name": "sbe-app-role"}


def test_ami_collector_only_returns_self_owned_images_that_match_the_pattern(
    session: Any, fixture_resources: dict[str, str]
) -> None:
    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)
    ami_names = {item.name for item in result.items if item.resource_type == "ami"}
    assert ami_names == {"sbe-app-2026"}


def test_terminated_instances_are_not_reported(session: Any, fixture_resources: dict[str, str]) -> None:
    ec2 = session.client("ec2", region_name=REGION)
    ec2.terminate_instances(InstanceIds=[fixture_resources["instance"]])
    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)
    assert all(item.identifier != fixture_resources["instance"] for item in result.items)


# ---------------------------------------------------------------------------------------------------------------------
# D2-4 and T-D2-03: pagination


def test_T_D2_03_pagination_reads_every_page_of_the_ec2_collector(session: Any) -> None:
    """More items than one page: three scripted pages (3 + 2 + 1 subnets). Every page is read; none is dropped."""
    script = _Scripted(
        [
            (
                "page",
                {"Subnets": [_subnet(f"subnet-0000000{i}", f"10.1.{i}.0/24") for i in range(3)], "NextToken": "t1"},
            ),
            (
                "page",
                {"Subnets": [_subnet(f"subnet-0000001{i}", f"10.2.{i}.0/24") for i in range(2)], "NextToken": "t2"},
            ),
            ("page", {"Subnets": [_subnet("subnet-00000020", "10.3.0.0/24")]}),
        ]
    )
    session.events.register_first("before-call.ec2.DescribeSubnets", script)

    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN, page_size=5)

    subnet_outcome = next(o for o in result.outcomes if o.resource_type == "subnet")
    assert subnet_outcome.complete is True
    assert subnet_outcome.pages == 3
    subnet_ids = {item.identifier for item in result.items if item.resource_type == "subnet"}
    assert len(subnet_ids) == 6
    assert script.calls == 3


def test_T_D2_03_pagination_reads_every_page_of_the_iam_collector(session: Any) -> None:
    iam = session.client("iam", region_name=REGION)
    for index in range(7):
        iam.create_instance_profile(InstanceProfileName=f"sbe-profile-{index}")

    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN, page_size=5)

    profile_outcome = next(o for o in result.outcomes if o.resource_type == "instance_profile")
    assert profile_outcome.complete is True
    assert profile_outcome.pages == 2
    names = {item.identifier for item in result.items if item.resource_type == "instance_profile"}
    assert names == {f"sbe-profile-{index}" for index in range(7)}


def test_partial_failure_on_a_later_page_gives_partial_and_marks_items_unverified(session: Any) -> None:
    script = _Scripted(
        [
            ("page", {"Subnets": [_subnet("subnet-00000001", "10.1.0.0/24")], "NextToken": "t1"}),
            ("error", "RequestLimitExceeded"),
        ]
    )
    session.events.register_first("before-call.ec2.DescribeSubnets", script)

    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)

    assert result.status == "partial"
    assert result.error_code == "RequestLimitExceeded"
    subnet_outcome = next(o for o in result.outcomes if o.resource_type == "subnet")
    assert subnet_outcome.complete is False
    assert subnet_outcome.pages == 1
    assert result.items, "items read before the failure are kept, but marked unverified"
    assert all(item.status == "unverified" for item in result.items)
    assert "deployed" not in {item.status for item in result.items}


# ---------------------------------------------------------------------------------------------------------------------
# D2-4 and T-D2-04: access denied


def test_T_D2_04_access_denied_gives_failed_with_error_code_and_no_rows(
    session: Any, fixture_resources: dict[str, str]
) -> None:
    deny_all = _Scripted([("error", "UnauthorizedOperation")])
    session.events.register_first("before-call.*.*", deny_all)

    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)

    assert result.status == "failed"
    assert result.error_code == "UnauthorizedOperation"
    assert result.items == ()
    assert all(not outcome.complete and outcome.pages == 0 for outcome in result.outcomes)
    assert deny_all.calls == len(result.outcomes)


# ---------------------------------------------------------------------------------------------------------------------
# D2-5 and T-D2-05: allowlist


def test_T_D2_05_no_value_outside_the_allowlist_is_stored(session: Any, fixture_resources: dict[str, str]) -> None:
    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)
    sts = session.client("sts", region_name=REGION)
    account_id = sts.get_caller_identity()["Account"]

    blob = json.dumps(
        [
            {
                "type": item.resource_type,
                "id": item.identifier,
                "name": item.name,
                "status": item.status,
                "attributes": dict(item.attributes),
            }
            for item in result.items
        ]
    )

    assert set(ALLOWED_RESOURCE_TYPES) >= {item.resource_type for item in result.items}
    for item in result.items:
        assert set(item.attributes) <= {"vpc_id", "cidr_block", "availability_zone", "role_name"}
    assert "arn:" not in blob
    assert account_id not in blob
    assert "owner-tag-test-value" not in blob
    assert "user-data-test-value" not in blob
    assert re.search(r"\b\d{12}\b", blob) is None
    assert all(item.status in {"unmanaged", "unverified"} for item in result.items)


def test_T_D2_05_discovered_item_refuses_a_value_outside_its_rule() -> None:
    with pytest.raises(ValueError, match="allowlist"):
        DiscoveredItem("vpc", "vpc-0123456789abcdef0", "net", "unmanaged", {"owner": "someone"})
    with pytest.raises(ValueError, match="identifier"):
        DiscoveredItem("vpc", "scheme:vpc/0", None, "unmanaged", {})
    with pytest.raises(ValueError, match="status"):
        DiscoveredItem("vpc", "vpc-0123456789abcdef0", None, "deployed-ish", {})
    with pytest.raises(ValueError, match="name"):
        DiscoveredItem("vpc", "vpc-0123456789abcdef0", "tab\tname", "unmanaged", {})


def test_invalid_ami_pattern_and_page_size_are_refused(session: Any) -> None:
    with pytest.raises(DiscoveryConfigError):
        discover_aws_inventory(session, REGION, ami_name_pattern="")
    with pytest.raises(DiscoveryConfigError):
        discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN, page_size=2)
