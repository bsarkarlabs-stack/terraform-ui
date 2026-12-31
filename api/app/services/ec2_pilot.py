"""H02 dedicated EC2 stack pilot: eligibility checks against synthetic evidence (master 13.1 scenario 2, 13.2).

Pure checks. No I/O: no AWS, Git, Terraform state, Cursor, database or network call. The caller supplies dummy facts
for an existing VPC, subnet, image, instance type, volumes, security groups, instance profile, VPC stack outputs and
the backend key. The pilot returns field-specific errors before anything is written. It never generates Terraform,
never plans or applies, and never reads state.

Rules:
- Only evidence_source == "synthetic" is accepted. A live source is refused because no live integration exists in
  this build. Every result is marked simulated.
- The checks collect every error, so the caller can show all of them. A request with any error is not ready, and its
  next action is "stop". Only a request with no errors reaches "cursor_patch".
- Messages never echo caller input. They name the field and the rule.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable
from dataclasses import dataclass

EVIDENCE_SYNTHETIC = "synthetic"
ARCHITECTURES = frozenset({"x86_64", "arm64"})
MAX_SECURITY_GROUPS = 5
MAX_VOLUMES = 8
MIN_VOLUME_GIB = 1
MAX_VOLUME_GIB = 16384
REQUIRED_DEPENDENCY_OUTPUTS = frozenset({"vpc_id", "subnet_ids"})

PILOT_STEPS = (
    "check_inputs",
    "check_network",
    "check_image",
    "check_storage",
    "check_iam",
    "check_security_groups",
    "check_dependencies",
    "check_backend",
    "ready_for_patch",
)

_REGION = re.compile(r"^[a-z]{2}(-[a-z]+)+-[0-9]$")
_STACK_DIR = re.compile(r"^[0-9]{2}-[a-z0-9-]{2,40}$")
_STATE_KEY = re.compile(r"^[a-z0-9][a-z0-9_.-]*(/[a-z0-9][a-z0-9_.-]*)+\.tfstate$")


@dataclass(frozen=True)
class Vpc:
    vpc_id: str
    cidr: str
    account_ref: str
    state: str


@dataclass(frozen=True)
class Subnet:
    subnet_id: str
    vpc_id: str
    cidr: str
    availability_zone: str
    state: str


@dataclass(frozen=True)
class Image:
    image_id: str
    architecture: str
    verified: bool


@dataclass(frozen=True)
class InstanceType:
    name: str
    architectures: tuple[str, ...]


@dataclass(frozen=True)
class Volume:
    size_gib: int
    encrypted: bool


@dataclass(frozen=True)
class SecurityGroup:
    group_id: str
    vpc_id: str
    shared: bool
    open_to_world: bool


@dataclass(frozen=True)
class InstanceProfile:
    name: str
    account_ref: str
    verified: bool
    wildcard_actions: bool


@dataclass(frozen=True)
class Dependency:
    state_key: str
    verified: bool
    outputs: frozenset[str]


@dataclass(frozen=True)
class Ec2PilotRequest:
    evidence_source: str
    region: str
    account_ref: str
    account_verified: bool
    stack_source_dir: str
    existing_stack_dirs: frozenset[str]
    existing_ec2_root: bool
    vpc: Vpc
    subnet: Subnet
    image: Image
    instance_type: InstanceType
    volumes: tuple[Volume, ...]
    security_groups: tuple[SecurityGroup, ...]
    profile: InstanceProfile | None
    dependency: Dependency
    state_key: str
    existing_state_keys: frozenset[str]


@dataclass(frozen=True)
class Ec2PilotResult:
    ok: bool
    errors: dict[str, str]
    steps_passed: tuple[str, ...]
    next_action: str
    simulated: bool = True


Errors = dict[str, list[str]]


def _add(errors: Errors, field: str, message: str) -> None:
    errors.setdefault(field, []).append(message)


def _check_inputs(req: Ec2PilotRequest, errors: Errors) -> None:
    if req.evidence_source != EVIDENCE_SYNTHETIC:
        _add(errors, "evidence_source", "Only synthetic evidence is accepted. Live evidence is not available.")
    if not _REGION.match(req.region):
        _add(errors, "region", "The region is not a valid AWS region name.")
    if not req.account_verified:
        _add(errors, "account_ref", "The AWS account reference is not verified.")
    if not _STACK_DIR.match(req.stack_source_dir):
        _add(errors, "stack_source_dir", "The stack directory name is not valid.")
    elif req.stack_source_dir in req.existing_stack_dirs:
        _add(errors, "stack_source_dir", "A stack with this directory already exists.")
    if req.existing_ec2_root:
        _add(errors, "stack_source_dir", "An EC2 root stack already exists. Reuse it instead of creating another.")


def _check_network(req: Ec2PilotRequest, errors: Errors) -> None:
    vpc, subnet = req.vpc, req.subnet
    if vpc.account_ref != req.account_ref:
        _add(errors, "vpc_id", "The VPC belongs to another account.")
    if vpc.state != "available":
        _add(errors, "vpc_id", "The VPC is not available.")
    if subnet.vpc_id != vpc.vpc_id:
        _add(errors, "subnet_id", "The subnet is not in the selected VPC.")
    if subnet.state != "available":
        _add(errors, "subnet_id", "The subnet is not available.")
    try:
        vpc_net = ipaddress.ip_network(vpc.cidr, strict=True)
        subnet_net = ipaddress.ip_network(subnet.cidr, strict=True)
    except ValueError:
        _add(errors, "cidr", "The VPC or subnet CIDR is not valid.")
    else:
        if vpc_net.version != subnet_net.version or not subnet_net.subnet_of(vpc_net):
            _add(errors, "cidr", "The subnet CIDR is outside the VPC CIDR.")
    if not subnet.availability_zone.startswith(req.region):
        _add(errors, "availability_zone", "The availability zone is not in the region.")


def _check_image(req: Ec2PilotRequest, errors: Errors) -> None:
    image, itype = req.image, req.instance_type
    if not image.verified:
        _add(errors, "image_id", "The image is not verified.")
    if image.architecture not in ARCHITECTURES:
        _add(errors, "image_id", "The image architecture is not supported.")
    if not itype.name:
        _add(errors, "instance_type", "An instance type is required.")
    elif image.architecture not in itype.architectures:
        _add(errors, "instance_type", "The instance type does not support the image architecture.")


def _check_storage(req: Ec2PilotRequest, errors: Errors) -> None:
    if not req.volumes:
        _add(errors, "volumes", "A root volume is required.")
    elif len(req.volumes) > MAX_VOLUMES:
        _add(errors, "volumes", f"At most {MAX_VOLUMES} volumes are allowed.")
    for index, volume in enumerate(req.volumes, start=1):
        if not volume.encrypted:
            _add(errors, "volumes", f"Volume {index} is not encrypted.")
        if not MIN_VOLUME_GIB <= volume.size_gib <= MAX_VOLUME_GIB:
            _add(errors, "volumes", f"Volume {index} has a size outside the allowed range.")


def _check_iam(req: Ec2PilotRequest, errors: Errors) -> None:
    profile = req.profile
    if profile is None:
        _add(errors, "instance_profile", "An instance profile is required.")
        return
    if profile.account_ref != req.account_ref:
        _add(errors, "instance_profile", "The instance profile belongs to another account.")
    if not profile.verified:
        _add(errors, "instance_profile", "The instance profile is not verified.")
    if profile.wildcard_actions:
        _add(errors, "instance_profile", "The instance profile grants wildcard actions. Use a narrower policy.")


def _check_security_groups(req: Ec2PilotRequest, errors: Errors) -> None:
    groups = req.security_groups
    if not groups:
        _add(errors, "security_group_ids", "At least one security group is required.")
    elif len(groups) > MAX_SECURITY_GROUPS:
        _add(errors, "security_group_ids", f"At most {MAX_SECURITY_GROUPS} security groups are allowed.")
    for group in groups:
        if group.vpc_id != req.vpc.vpc_id:
            _add(errors, "security_group_ids", "A security group is not in the selected VPC.")
        if group.open_to_world:
            _add(errors, "security_group_ids", "A security group allows ingress from anywhere. Refused by default.")
        if group.shared:
            _add(errors, "security_group_ids", "A shared security group needs a separate approval. Not in a pilot.")


def _check_dependencies(req: Ec2PilotRequest, errors: Errors) -> None:
    dependency = req.dependency
    if not dependency.verified:
        _add(errors, "dependency", "The VPC stack outputs are not verified.")
    missing = sorted(REQUIRED_DEPENDENCY_OUTPUTS - dependency.outputs)
    if missing:
        _add(errors, "dependency", f"Missing VPC stack outputs: {', '.join(missing)}.")


def _check_backend(req: Ec2PilotRequest, errors: Errors) -> None:
    if not _STATE_KEY.match(req.state_key):
        _add(errors, "state_key", "The state key is not valid.")
    if req.state_key in req.existing_state_keys:
        _add(errors, "state_key", "The state key is already used. The backend must be new and unique.")
    if req.state_key == req.dependency.state_key:
        _add(errors, "state_key", "The state key must not reuse the VPC stack's state.")


_CHECKS: tuple[tuple[str, Callable[[Ec2PilotRequest, Errors], None]], ...] = (
    ("check_inputs", _check_inputs),
    ("check_network", _check_network),
    ("check_image", _check_image),
    ("check_storage", _check_storage),
    ("check_iam", _check_iam),
    ("check_security_groups", _check_security_groups),
    ("check_dependencies", _check_dependencies),
    ("check_backend", _check_backend),
)


def run_ec2_pilot(req: Ec2PilotRequest) -> Ec2PilotResult:
    """Run every check against one synthetic request. Pure: the result depends only on the request."""
    errors: Errors = {}
    passed: list[str] = []
    for name, check in _CHECKS:
        before = sum(len(messages) for messages in errors.values())
        check(req, errors)
        if sum(len(messages) for messages in errors.values()) == before:
            passed.append(name)
    ok = not errors
    if ok:
        passed.append("ready_for_patch")
    return Ec2PilotResult(
        ok=ok,
        errors={field: " ".join(messages) for field, messages in sorted(errors.items())},
        steps_passed=tuple(passed),
        next_action="cursor_patch" if ok else "stop",
    )
