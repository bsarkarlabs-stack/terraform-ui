"""Dedicated EC2 pilot eligibility (H02). Flag ec2_pilot (off means 404). Read-only: no row is written and no audit row
is added for a successful check.

The caller supplies synthetic facts for a VPC, subnet, image and so on (dummy integration only). The server adds the
existing stack directories and state references of this project, so a duplicate directory, an existing EC2 root or a
reused backend key is refused whatever the caller sends. Any caller-supplied "verified" flag is only a synthetic fact:
this route does not check it against a live connection, and the pilot never reads AWS, state or Git.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, select

from app.auth.identity import runtime_engine
from app.auth.rbac import ProjectContext, require_project
from app.db.schema import stacks
from app.feature_flags import require_feature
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

router = APIRouter(prefix="/api/v1/projects", tags=["ec2-pilot"])
_read = require_project("read")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VpcIn(_Strict):
    vpc_id: str = Field(min_length=1, max_length=64)
    cidr: str = Field(min_length=1, max_length=43)
    account_ref: str = Field(min_length=1, max_length=120)
    state: str = Field(min_length=1, max_length=32)


class SubnetIn(_Strict):
    subnet_id: str = Field(min_length=1, max_length=64)
    vpc_id: str = Field(min_length=1, max_length=64)
    cidr: str = Field(min_length=1, max_length=43)
    availability_zone: str = Field(min_length=1, max_length=32)
    state: str = Field(min_length=1, max_length=32)


class ImageIn(_Strict):
    image_id: str = Field(min_length=1, max_length=64)
    architecture: str = Field(min_length=1, max_length=16)
    verified: bool


class InstanceTypeIn(_Strict):
    name: str = Field(max_length=64)
    architectures: list[Annotated[str, Field(min_length=1, max_length=16)]] = Field(max_length=8)


class VolumeIn(_Strict):
    size_gib: int = Field(ge=0, le=100000)
    encrypted: bool


class SecurityGroupIn(_Strict):
    group_id: str = Field(min_length=1, max_length=64)
    vpc_id: str = Field(min_length=1, max_length=64)
    shared: bool
    open_to_world: bool


class ProfileIn(_Strict):
    name: str = Field(min_length=1, max_length=128)
    account_ref: str = Field(min_length=1, max_length=120)
    verified: bool
    wildcard_actions: bool


class DependencyIn(_Strict):
    state_key: str = Field(min_length=1, max_length=200)
    verified: bool
    outputs: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(max_length=16)


class EligibilityIn(_Strict):
    evidence_source: Literal["synthetic", "live"]
    region: str = Field(min_length=1, max_length=32)
    account_ref: str = Field(min_length=1, max_length=120)
    account_verified: bool
    stack_source_dir: str = Field(min_length=1, max_length=200)
    vpc: VpcIn
    subnet: SubnetIn
    image: ImageIn
    instance_type: InstanceTypeIn
    volumes: list[VolumeIn] = Field(max_length=16)
    security_groups: list[SecurityGroupIn] = Field(max_length=16)
    profile: ProfileIn | None = None
    dependency: DependencyIn
    state_key: str = Field(min_length=1, max_length=200)


class EligibilityOut(BaseModel):
    ok: bool
    errors: dict[str, str]
    steps_passed: list[str]
    next_action: str
    simulated: bool
    read_only: bool


def load_existing_stacks(conn: Connection, project_id: uuid.UUID) -> tuple[frozenset[str], frozenset[str], bool]:
    """The stack directories, the state references and whether an EC2 root exists, for one project id only."""
    rows = conn.execute(
        select(stacks.c.source_dir, stacks.c.state_key_ref).where(stacks.c.project_id == project_id)
    ).all()
    dirs = frozenset(row.source_dir for row in rows)
    state_keys = frozenset(row.state_key_ref for row in rows if row.state_key_ref)
    has_ec2_root = any("ec2" in row.source_dir.lower() for row in rows)
    return dirs, state_keys, has_ec2_root


def _to_request(
    body: EligibilityIn, dirs: frozenset[str], state_keys: frozenset[str], ec2_root: bool
) -> Ec2PilotRequest:
    profile = body.profile
    return Ec2PilotRequest(
        evidence_source=body.evidence_source,
        region=body.region,
        account_ref=body.account_ref,
        account_verified=body.account_verified,
        stack_source_dir=body.stack_source_dir,
        existing_stack_dirs=dirs,
        existing_ec2_root=ec2_root,
        vpc=Vpc(body.vpc.vpc_id, body.vpc.cidr, body.vpc.account_ref, body.vpc.state),
        subnet=Subnet(
            body.subnet.subnet_id,
            body.subnet.vpc_id,
            body.subnet.cidr,
            body.subnet.availability_zone,
            body.subnet.state,
        ),
        image=Image(body.image.image_id, body.image.architecture, body.image.verified),
        instance_type=InstanceType(body.instance_type.name, tuple(body.instance_type.architectures)),
        volumes=tuple(Volume(v.size_gib, v.encrypted) for v in body.volumes),
        security_groups=tuple(
            SecurityGroup(g.group_id, g.vpc_id, g.shared, g.open_to_world) for g in body.security_groups
        ),
        profile=(
            InstanceProfile(profile.name, profile.account_ref, profile.verified, profile.wildcard_actions)
            if profile is not None
            else None
        ),
        dependency=Dependency(body.dependency.state_key, body.dependency.verified, frozenset(body.dependency.outputs)),
        state_key=body.state_key,
        existing_state_keys=state_keys,
    )


@router.post(
    "/{slug}/ec2-pilot/eligibility",
    response_model=EligibilityOut,
    dependencies=[Depends(require_feature("ec2_pilot"))],
)
def check_ec2_pilot_eligibility(
    body: EligibilityIn,
    request: Request,
    ctx: ProjectContext = Depends(_read),
) -> EligibilityOut:
    """Check one dedicated EC2 stack against synthetic facts. Returns field-specific errors. Writes nothing."""
    engine = runtime_engine(request)
    with engine.connect() as conn:
        dirs, state_keys, ec2_root = load_existing_stacks(conn, ctx.project_id)
    result = run_ec2_pilot(_to_request(body, dirs, state_keys, ec2_root))
    return EligibilityOut(
        ok=result.ok,
        errors=dict(result.errors),
        steps_passed=list(result.steps_passed),
        next_action=result.next_action,
        simulated=result.simulated,
        read_only=True,
    )
