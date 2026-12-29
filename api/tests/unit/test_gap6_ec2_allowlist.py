"""GAP-6 (architecture review, 29 Dec 2026): key pair and instance type discovery on the EC2 allowlist. moto only.

Both operations are read-only Describe calls and each has its own test. The allowlist stays closed: the test below
compares it with the reviewed set, and the write operations on key pairs and instance types are refused before sending.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest
from moto import mock_aws

from app.integrations.aws_discovery import (
    ALLOWED_OPERATIONS,
    AwsCredentials,
    ReadOnlyViolationError,
    collect_instance_type_catalog,
    create_read_only_client,
    create_session,
    discover_aws_inventory,
    is_allowlisted_operation,
)

REGION = "us-east-1"
ROLE_REF = "sbe-discovery-read"
PLACEHOLDER_CREDENTIAL = "FAKE_TOKEN_FOR_TEST"
AMI_PATTERN = "sbe-*"
REVIEWED_EC2 = frozenset(
    {
        "DescribeVpcs",
        "DescribeSubnets",
        "DescribeSecurityGroups",
        "DescribeRouteTables",
        "DescribeImages",
        "DescribeInstances",
        "DescribeKeyPairs",
        "DescribeInstanceTypes",
    }
)


class _StaticResolver:
    def resolve(self, read_role_ref: str) -> Any:
        assert read_role_ref == ROLE_REF
        return AwsCredentials(access_key_id="FAKE_KEY_FOR_TEST", secret_access_key=PLACEHOLDER_CREDENTIAL)


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", os.devnull)
    monkeypatch.setenv("AWS_CONFIG_FILE", os.devnull)
    with mock_aws():
        yield create_session(_StaticResolver(), ROLE_REF, REGION)


def test_gap6_the_ec2_allowlist_is_exactly_the_reviewed_set() -> None:
    assert ALLOWED_OPERATIONS["ec2"] == REVIEWED_EC2
    assert ALLOWED_OPERATIONS["iam"] == frozenset({"ListInstanceProfiles"})


def test_gap6_describe_key_pairs_is_allowlisted_and_a_key_pair_write_is_not() -> None:
    assert is_allowlisted_operation("ec2", "DescribeKeyPairs")
    assert not is_allowlisted_operation("ec2", "CreateKeyPair")
    assert not is_allowlisted_operation("ec2", "ImportKeyPair")
    assert not is_allowlisted_operation("ec2", "DeleteKeyPair")


def test_gap6_describe_instance_types_is_allowlisted_and_an_instance_write_is_not() -> None:
    assert is_allowlisted_operation("ec2", "DescribeInstanceTypes")
    assert not is_allowlisted_operation("ec2", "RunInstances")
    assert not is_allowlisted_operation("ec2", "ModifyInstanceAttribute")


def test_gap6_key_pair_collector_returns_the_id_and_the_name_only(session: Any) -> None:
    ec2 = session.client("ec2", region_name=REGION)
    created = ec2.create_key_pair(KeyName="sbe-ops-key")
    key_pair_id = created["KeyPairId"]

    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)

    items = [item for item in result.items if item.resource_type == "key_pair"]
    assert [(item.identifier, item.name) for item in items] == [(key_pair_id, "sbe-ops-key")]
    assert dict(items[0].attributes) == {}
    outcome = next(o for o in result.outcomes if o.resource_type == "key_pair")
    assert outcome.complete is True
    assert outcome.rejected == 0
    assert created["KeyMaterial"] not in repr(items)


def test_gap6_a_key_pair_name_with_an_account_id_is_not_stored(session: Any) -> None:
    ec2 = session.client("ec2", region_name=REGION)
    ec2.create_key_pair(KeyName="ops-123456789012")

    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)

    items = [item for item in result.items if item.resource_type == "key_pair"]
    assert len(items) == 1
    assert items[0].name is None
    assert "123456789012" not in repr(items)


def test_gap6_instance_types_are_a_catalog_and_never_an_inventory_item(session: Any) -> None:
    result = discover_aws_inventory(session, REGION, ami_name_pattern=AMI_PATTERN)

    assert not [item for item in result.items if item.resource_type == "instance_type"]
    assert all(outcome.resource_type != "instance_type" for outcome in result.outcomes)


def test_gap6_instance_type_catalog_reads_current_generation_names_and_families(session: Any) -> None:
    catalog = collect_instance_type_catalog(session, REGION)

    assert catalog.status == "succeeded"
    assert catalog.error_code is None
    names = {entry.name: entry.family for entry in catalog.entries}
    assert names["t3.micro"] == "t3"
    assert all("." in name for name in names)
    assert len(names) == len(catalog.entries), "names are unique"


def test_gap6_the_catalog_read_calls_only_describe_instance_types(session: Any) -> None:
    seen: list[tuple[str, str]] = []

    def record(model: Any, **_kwargs: Any) -> None:
        seen.append((str(model.service_model.service_name), str(model.name)))

    session.events.register("before-call.*.*", record)
    collect_instance_type_catalog(session, REGION)

    assert seen and set(seen) == {("ec2", "DescribeInstanceTypes")}


@pytest.mark.parametrize(
    ("operation", "kwargs"),
    [
        ("create_key_pair", {"KeyName": "sbe-new"}),
        ("import_key_pair", {"KeyName": "sbe-new", "PublicKeyMaterial": b"ssh-rsa FAKE"}),
        ("delete_key_pair", {"KeyName": "sbe-new"}),
    ],
)
def test_gap6_a_key_pair_write_is_refused_before_it_is_sent(
    session: Any, operation: str, kwargs: dict[str, Any]
) -> None:
    client = create_read_only_client(session, "ec2", REGION)

    with pytest.raises(ReadOnlyViolationError):
        getattr(client, operation)(**kwargs)
