"""H02 dedicated EC2 stack pilot (T-H02). Synthetic dummy facts only: no AWS, Git, state, Cursor or database call.

The module under test is pure. These tests build every fact in memory, so no integration is contacted.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable

import pytest

from app.services import ec2_pilot
from app.services.ec2_pilot import (
    Dependency,
    Ec2PilotRequest,
    Image,
    InstanceProfile,
    InstanceType,
    SecurityGroup,
    Subnet,
    Volume,
    Vpc,
    run_ec2_pilot,
)

REGION = "us-east-1"
ACCOUNT = "synthetic-uat-account"
VPC_ID = "vpc-synthetic0001"


def _valid() -> Ec2PilotRequest:
    return Ec2PilotRequest(
        evidence_source="synthetic",
        region=REGION,
        account_ref=ACCOUNT,
        account_verified=True,
        stack_source_dir="17-ec2-pilot",
        existing_stack_dirs=frozenset({"01-vpc", "02-eks"}),
        existing_ec2_root=False,
        vpc=Vpc(vpc_id=VPC_ID, cidr="10.20.0.0/16", account_ref=ACCOUNT, state="available"),
        subnet=Subnet(
            subnet_id="subnet-synthetic0001",
            vpc_id=VPC_ID,
            cidr="10.20.10.0/24",
            availability_zone="us-east-1a",
            state="available",
        ),
        image=Image(image_id="ami-synthetic0001", architecture="x86_64", verified=True),
        instance_type=InstanceType(name="t3.micro", architectures=("x86_64", "arm64")),
        volumes=(Volume(size_gib=20, encrypted=True), Volume(size_gib=50, encrypted=True)),
        security_groups=(SecurityGroup("sg-synthetic0001", VPC_ID, shared=False, open_to_world=False),),
        profile=InstanceProfile(
            name="synthetic-ec2-profile", account_ref=ACCOUNT, verified=True, wildcard_actions=False
        ),
        dependency=Dependency(
            state_key="uat/01-vpc/terraform.tfstate",
            verified=True,
            outputs=frozenset({"vpc_id", "subnet_ids"}),
        ),
        state_key="uat/17-ec2-pilot/terraform.tfstate",
        existing_state_keys=frozenset({"uat/01-vpc/terraform.tfstate"}),
    )


def _replace(**changes: object) -> Ec2PilotRequest:
    return dataclasses.replace(_valid(), **changes)


def test_valid_synthetic_pilot_reaches_cursor_patch_and_is_marked_simulated() -> None:
    result = run_ec2_pilot(_valid())
    assert result.ok is True
    assert result.errors == {}
    assert result.next_action == "cursor_patch"
    assert result.simulated is True
    assert result.steps_passed == ec2_pilot.PILOT_STEPS


def test_live_evidence_is_refused_even_when_otherwise_valid() -> None:
    result = run_ec2_pilot(_replace(evidence_source="live"))
    assert result.ok is False
    assert "evidence_source" in result.errors
    assert result.next_action == "stop"


def test_step_names_are_the_planned_order() -> None:
    assert ec2_pilot.PILOT_STEPS[0] == "check_inputs"
    assert ec2_pilot.PILOT_STEPS[-1] == "ready_for_patch"
    assert len(ec2_pilot.PILOT_STEPS) == 9


def _mutate_subnet(**changes: object) -> Ec2PilotRequest:
    return _replace(subnet=dataclasses.replace(_valid().subnet, **changes))


def _mutate_image(**changes: object) -> Ec2PilotRequest:
    return _replace(image=dataclasses.replace(_valid().image, **changes))


def _mutate_profile(**changes: object) -> Ec2PilotRequest:
    profile = _valid().profile
    assert profile is not None
    return _replace(profile=dataclasses.replace(profile, **changes))


CASES: list[tuple[str, Callable[[], Ec2PilotRequest], str]] = [
    ("unverified account", lambda: _replace(account_verified=False), "account_ref"),
    ("bad stack directory", lambda: _replace(stack_source_dir="../etc"), "stack_source_dir"),
    ("duplicate stack directory", lambda: _replace(stack_source_dir="01-vpc"), "stack_source_dir"),
    ("EC2 root already exists", lambda: _replace(existing_ec2_root=True), "stack_source_dir"),
    ("VPC of another account", lambda: _replace(vpc=dataclasses.replace(_valid().vpc, account_ref="other")), "vpc_id"),
    ("VPC not available", lambda: _replace(vpc=dataclasses.replace(_valid().vpc, state="pending")), "vpc_id"),
    ("subnet in another VPC", lambda: _mutate_subnet(vpc_id="vpc-other"), "subnet_id"),
    ("subnet CIDR outside VPC", lambda: _mutate_subnet(cidr="10.99.0.0/24"), "cidr"),
    ("subnet CIDR overlaps VPC edge", lambda: _mutate_subnet(cidr="10.20.0.0/15"), "cidr"),
    ("malformed subnet CIDR", lambda: _mutate_subnet(cidr="10.20.10.5/24"), "cidr"),
    (
        "availability zone in another region",
        lambda: _mutate_subnet(availability_zone="eu-west-1a"),
        "availability_zone",
    ),
    ("unverified image", lambda: _mutate_image(verified=False), "image_id"),
    ("unsupported image architecture", lambda: _mutate_image(architecture="ppc64"), "image_id"),
    (
        "instance type does not support image architecture",
        lambda: _replace(instance_type=InstanceType(name="a1.medium", architectures=("arm64",))),
        "instance_type",
    ),
    (
        "no instance type",
        lambda: _replace(instance_type=InstanceType(name="", architectures=("x86_64",))),
        "instance_type",
    ),
    ("no volume", lambda: _replace(volumes=()), "volumes"),
    ("unencrypted root volume", lambda: _replace(volumes=(Volume(20, encrypted=False),)), "volumes"),
    (
        "unencrypted extra volume",
        lambda: _replace(volumes=(Volume(20, encrypted=True), Volume(50, encrypted=False))),
        "volumes",
    ),
    ("volume size zero", lambda: _replace(volumes=(Volume(0, encrypted=True),)), "volumes"),
    ("too many volumes", lambda: _replace(volumes=tuple(Volume(10, True) for _ in range(9))), "volumes"),
    ("no instance profile", lambda: _replace(profile=None), "instance_profile"),
    (
        "instance profile of another account",
        lambda: _mutate_profile(account_ref="other"),
        "instance_profile",
    ),
    ("unverified instance profile", lambda: _mutate_profile(verified=False), "instance_profile"),
    ("wildcard IAM actions", lambda: _mutate_profile(wildcard_actions=True), "instance_profile"),
    ("no security group", lambda: _replace(security_groups=()), "security_group_ids"),
    (
        "security group in another VPC",
        lambda: _replace(security_groups=(SecurityGroup("sg-x", "vpc-other", False, False),)),
        "security_group_ids",
    ),
    (
        "security group open to the world",
        lambda: _replace(security_groups=(SecurityGroup("sg-x", VPC_ID, False, True),)),
        "security_group_ids",
    ),
    (
        "shared security group without approval",
        lambda: _replace(security_groups=(SecurityGroup("sg-x", VPC_ID, True, False),)),
        "security_group_ids",
    ),
    (
        "too many security groups",
        lambda: _replace(security_groups=tuple(SecurityGroup(f"sg-{i}", VPC_ID, False, False) for i in range(6))),
        "security_group_ids",
    ),
    (
        "unverified VPC stack outputs",
        lambda: _replace(dependency=dataclasses.replace(_valid().dependency, verified=False)),
        "dependency",
    ),
    (
        "missing VPC stack output",
        lambda: _replace(dependency=dataclasses.replace(_valid().dependency, outputs=frozenset({"vpc_id"}))),
        "dependency",
    ),
    ("backend key already used", lambda: _replace(state_key="uat/01-vpc/terraform.tfstate"), "state_key"),
    (
        "backend key reuses an existing state",
        lambda: _replace(
            state_key="uat/17-ec2-pilot/terraform.tfstate",
            existing_state_keys=frozenset({"uat/17-ec2-pilot/terraform.tfstate"}),
        ),
        "state_key",
    ),
    ("backend key not a state file", lambda: _replace(state_key="uat/17-ec2-pilot/state.json"), "state_key"),
]


@pytest.mark.parametrize(("label", "build", "field"), CASES, ids=[case[0] for case in CASES])
def test_incompatible_combination_is_rejected_with_a_field_error(
    label: str, build: Callable[[], Ec2PilotRequest], field: str
) -> None:
    result = run_ec2_pilot(build())
    assert result.ok is False, label
    assert field in result.errors, (label, result.errors)
    assert result.next_action == "stop"
    assert "cursor_patch" not in result.steps_passed
    assert "ready_for_patch" not in result.steps_passed


def test_every_error_is_reported_together_without_echoing_input() -> None:
    result = run_ec2_pilot(
        _replace(
            account_verified=False,
            volumes=(Volume(20, encrypted=False),),
            profile=None,
        )
    )
    assert set(result.errors) >= {"account_ref", "volumes", "instance_profile"}
    for message in result.errors.values():
        assert ACCOUNT not in message
        assert "synthetic" not in message


def test_module_is_pure_and_imports_no_integration() -> None:
    source = ec2_pilot.__file__
    with open(source, encoding="utf-8") as handle:
        text = handle.read()
    for forbidden in ("boto", "subprocess", "requests", "socket", "sqlalchemy", "app.db", "app.integrations"):
        assert f"import {forbidden}" not in text
        assert f"from {forbidden}" not in text
