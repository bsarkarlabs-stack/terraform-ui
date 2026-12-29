"""Read-only AWS discovery (phase 02d, D.2).

Collects VPCs, subnets, security groups, route tables, AMIs owned by this account (filtered by a name pattern), EC2
instances (identifier and Name tag only) and IAM instance profiles (name and role name only).

Every client made here has a botocore before-call hook that refuses any (service, operation) pair that is not on the
explicit allowlist `ALLOWED_OPERATIONS`. The allowlist is deny-by-default: an operation name prefix (Describe, List,
Get) is never enough on its own, so sensitive reads such as secret values, decrypted parameters, object content and
key decryption are refused unless they are listed here, and none of them is. Pagination is handled for every
collector. A collector that fails after some pages keeps the items it read, but the run is `partial` and every item
is `unverified`. A run where no collector read a page is `failed` and returns no items.

Output is allowlisted: identifiers, names, CIDR blocks, availability zones, AMI names, VPC identifiers and role names.
No account IDs, no ARNs, no user data, and no tag other than Name is ever returned. This module performs no database
access. Role resolution is an interface. Until the owner approves a read role, the default resolver raises
NotConfiguredError.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Final, Protocol

import boto3  # type: ignore[import-untyped]  # boto3 ships no type information; values stay Any
from botocore.config import Config  # type: ignore[import-untyped]  # botocore ships no type information
from botocore.exceptions import (  # type: ignore[import-untyped]  # botocore ships no type information
    BotoCoreError,
    ClientError,
    EndpointConnectionError,
    NoCredentialsError,
)

from app.integrations.interfaces import NotConfiguredError

# The only AWS operations discovery may call: botocore service name -> exact operation names (CamelCase API names).
# Derived from the collectors in `_build_specs`; a test (T-D2-08) fails if an entry is not used by a collector, or a
# collector uses an operation that is not listed. Nothing is allowed by prefix. Every entry is a Describe or List
# call that returns identifiers, names, CIDR blocks, availability zones and role names.
ALLOWED_OPERATIONS: Final[Mapping[str, frozenset[str]]] = {
    "ec2": frozenset(
        {
            "DescribeVpcs",
            "DescribeSubnets",
            "DescribeSecurityGroups",
            "DescribeRouteTables",
            "DescribeImages",
            "DescribeInstances",
            # GAP-6 (architecture review, 29 Dec 2026): key pair names and instance type names. Both are Describe calls.
            "DescribeKeyPairs",
            "DescribeInstanceTypes",
        }
    ),
    "iam": frozenset({"ListInstanceProfiles"}),
}

# The six item states shared with the reconciliation rules (D.4). Discovery only ever assigns `unmanaged`
# (complete scan) or `unverified` (partial scan). Matching against Terraform sources is a later step.
ITEM_STATUSES: Final[tuple[str, ...]] = (
    "terraform_defined",
    "deployed",
    "not_deployed",
    "unmanaged",
    "pending",
    "unverified",
)
RUN_STATUSES: Final[tuple[str, ...]] = ("running", "succeeded", "failed", "partial")

_CLIENT_CONFIG: Final = Config(
    connect_timeout=5,
    read_timeout=30,
    retries={"max_attempts": 3, "mode": "standard"},
)
_REGION_RE: Final = re.compile(r"[a-z]{2}(?:-[a-z]+)+-\d{1,2}")
_ROLE_REF_RE: Final = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_ACCOUNT_ID_RE: Final = re.compile(r"\d{12}")
# R7: a 12-digit account ID written plainly or with at most one space or hyphen between digits (same shape as
# app.discovery.config). It is applied to every NAME only (name tags, AMI names, security group names, key pair names,
# role names). Identifiers are not names: a hex resource ID can contain 12 digits in a row, so they are never checked
# here. config.py cannot be imported from this module (it imports this module), so the shape is repeated.
_ACCOUNT_ID_IN_NAME_RE: Final = re.compile(r"(?<!\d)(?<!\d[ -])\d(?:[ -]?\d){11}(?!\d)(?![ -]\d)")
_ERROR_CODE_RE: Final = re.compile(r"[A-Za-z][A-Za-z0-9.]{0,63}")
_AMI_PATTERN_RE: Final = re.compile(r"[A-Za-z0-9*?._()/ -]{1,128}")
_NAME_RE: Final = re.compile(r"[\x20-\x7e]{1,256}")
_CIDR_RE: Final = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}")
_AZ_RE: Final = re.compile(r"[a-z0-9-]{1,32}")
_ROLE_NAME_RE: Final = re.compile(r"[A-Za-z0-9+=,.@_-]{1,64}")
_PROFILE_NAME_RE: Final = re.compile(r"[A-Za-z0-9+=,.@_-]{1,128}")
_VPC_ID_RE: Final = re.compile(r"vpc-[0-9a-f]{8,32}")
_SUBNET_ID_RE: Final = re.compile(r"subnet-[0-9a-f]{8,32}")
_SG_ID_RE: Final = re.compile(r"sg-[0-9a-f]{8,32}")
_RTB_ID_RE: Final = re.compile(r"rtb-[0-9a-f]{8,32}")
_AMI_ID_RE: Final = re.compile(r"ami-[0-9a-f]{8,32}")
_INSTANCE_ID_RE: Final = re.compile(r"i-[0-9a-f]{8,32}")
_KEY_PAIR_ID_RE: Final = re.compile(r"key-[0-9a-f]{8,32}")
_INSTANCE_TYPE_NAME_RE: Final = re.compile(r"[a-z0-9][a-z0-9.-]{1,62}")

# The single source of truth for what may leave this module: resource type -> identifier rule and attribute rules.
_IDENTIFIER_RULES: Final[dict[str, re.Pattern[str]]] = {
    "vpc": _VPC_ID_RE,
    "subnet": _SUBNET_ID_RE,
    "security_group": _SG_ID_RE,
    "route_table": _RTB_ID_RE,
    "ami": _AMI_ID_RE,
    "instance": _INSTANCE_ID_RE,
    "instance_profile": _PROFILE_NAME_RE,
    "key_pair": _KEY_PAIR_ID_RE,
}
_ATTRIBUTE_RULES: Final[dict[str, dict[str, re.Pattern[str]]]] = {
    "vpc": {"cidr_block": _CIDR_RE},
    "subnet": {"vpc_id": _VPC_ID_RE, "cidr_block": _CIDR_RE, "availability_zone": _AZ_RE},
    "security_group": {"vpc_id": _VPC_ID_RE},
    "route_table": {"vpc_id": _VPC_ID_RE},
    "ami": {},
    "instance": {},
    "instance_profile": {"role_name": _ROLE_NAME_RE},
    "key_pair": {},
}
ALLOWED_RESOURCE_TYPES: Final[frozenset[str]] = frozenset(_IDENTIFIER_RULES)
# The attributes that hold a user-chosen name (R7): the account-ID check applies to them as it does to `name`.
_NAME_ATTRIBUTES: Final[frozenset[str]] = frozenset({"role_name"})


class ReadOnlyViolationError(RuntimeError):
    """A client was asked to call an operation that is not Describe, List or Get. The call was never sent."""


class DiscoveryConfigError(ValueError):
    """A region label, role reference or name pattern is malformed."""


@dataclass(frozen=True)
class DiscoveredItem:
    resource_type: str
    identifier: str
    name: str | None
    status: str
    attributes: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        identifier_rule = _IDENTIFIER_RULES.get(self.resource_type)
        if identifier_rule is None:
            raise ValueError("resource type is not allowlisted")
        if identifier_rule.fullmatch(self.identifier) is None:
            raise ValueError("identifier does not match its allowlist rule")
        if self.name is not None and _NAME_RE.fullmatch(self.name) is None:
            raise ValueError("name is not printable ASCII within the length limit")
        if self.name is not None and _ACCOUNT_ID_IN_NAME_RE.search(self.name) is not None:
            raise ValueError("name carries an account-ID-shaped value")
        if self.status not in ITEM_STATUSES:
            raise ValueError("status is not one of the six item states")
        rules = _ATTRIBUTE_RULES[self.resource_type]
        for key, value in self.attributes.items():
            rule = rules.get(key)
            if rule is None or rule.fullmatch(value) is None:
                raise ValueError("attribute is not allowlisted for this resource type")
            if key in _NAME_ATTRIBUTES and _ACCOUNT_ID_IN_NAME_RE.search(value) is not None:
                raise ValueError("attribute name carries an account-ID-shaped value")


@dataclass(frozen=True)
class CollectorOutcome:
    resource_type: str
    complete: bool
    pages: int
    rejected: int
    error_code: str | None


@dataclass(frozen=True)
class AwsDiscoveryResult:
    status: str
    error_code: str | None
    items: tuple[DiscoveredItem, ...]
    outcomes: tuple[CollectorOutcome, ...]


@dataclass(frozen=True)
class AwsCredentials:
    access_key_id: str = field(repr=False)
    secret_access_key: str = field(repr=False)
    session_token: str | None = field(default=None, repr=False)


class RoleResolver(Protocol):
    """Turns the read-role reference of an AWS connection into credentials. Real resolution needs owner approval."""

    def resolve(self, read_role_ref: str) -> AwsCredentials: ...


class NotConfiguredRoleResolver:
    def resolve(self, read_role_ref: str) -> AwsCredentials:
        raise NotConfiguredError("AWS read role is not configured (Stage D, owner-approved read role)")


def is_allowlisted_operation(service: str, operation: str) -> bool:
    """True only for an exact (service, operation) pair on the allowlist. Unknown services are refused."""
    return operation in ALLOWED_OPERATIONS.get(service, frozenset())


def refuse_non_allowlisted_operation(model: Any, **_kwargs: Any) -> None:
    """botocore before-call hook. Raises before any request is signed or sent."""
    service = str(model.service_model.service_name)
    operation = str(model.name)
    if not is_allowlisted_operation(service, operation):
        raise ReadOnlyViolationError(f"{service}.{operation} is not on the discovery allowlist; discovery refuses it")


def validate_region(region: str) -> str:
    if _REGION_RE.fullmatch(region) is None:
        raise DiscoveryConfigError("region label is malformed")
    return region


def validate_role_ref(read_role_ref: str) -> str:
    if _ROLE_REF_RE.fullmatch(read_role_ref) is None or _ACCOUNT_ID_RE.search(read_role_ref) is not None:
        raise DiscoveryConfigError("read role reference must be a short reference name, not an ARN or account ID")
    return read_role_ref


def create_session(resolver: RoleResolver, read_role_ref: str, region: str) -> Any:
    """Build a boto3 session for the region label from credentials the resolver returns."""
    validate_region(region)
    validate_role_ref(read_role_ref)
    credentials = resolver.resolve(read_role_ref)
    return boto3.Session(
        aws_access_key_id=credentials.access_key_id,
        aws_secret_access_key=credentials.secret_access_key,
        aws_session_token=credentials.session_token,
        region_name=region,
    )


def create_read_only_client(session: Any, service: str, region: str) -> Any:
    client = session.client(service, region_name=region, config=_CLIENT_CONFIG)
    client.meta.events.register_first("before-call.*.*", refuse_non_allowlisted_operation)
    return client


def _name_tag(tags: Any) -> str | None:
    if not isinstance(tags, list):
        return None
    for tag in tags:
        if isinstance(tag, Mapping) and tag.get("Key") == "Name":
            value = tag.get("Value")
            return value if isinstance(value, str) else None
    return None


def _clean_name(value: Any) -> str | None:
    """A user-chosen name that may be stored: printable ASCII within the limit and no account-ID-shaped value (R7).
    Any other name is dropped (None), so the item itself is still kept and its identifier is unchanged."""
    if not isinstance(value, str) or _NAME_RE.fullmatch(value) is None:
        return None
    if _ACCOUNT_ID_IN_NAME_RE.search(value) is not None:
        return None
    return value


def _item(
    resource_type: str,
    identifier: Any,
    name: Any,
    attributes: Mapping[str, Any],
) -> DiscoveredItem | None:
    """Build an item from AWS values. Returns None when a value falls outside the allowlist (counted as rejected)."""
    clean_attributes: dict[str, str] = {}
    for key, value in attributes.items():
        if value is None:
            continue
        if not isinstance(value, str):
            return None
        if key in _NAME_ATTRIBUTES:
            cleaned = _clean_name(value)  # an account-ID-shaped role name is dropped; the rest of the item is kept
            if cleaned is not None:
                clean_attributes[key] = cleaned
            continue
        clean_attributes[key] = value
    if not isinstance(identifier, str):
        return None
    clean_name = _clean_name(name)
    try:
        # The status is a placeholder; the run assigns the real one when it knows whether the scan was complete.
        return DiscoveredItem(resource_type, identifier, clean_name, "unverified", clean_attributes)
    except ValueError:
        return None


def _vpc(raw: Mapping[str, Any]) -> DiscoveredItem | None:
    return _item("vpc", raw.get("VpcId"), _name_tag(raw.get("Tags")), {"cidr_block": raw.get("CidrBlock")})


def _subnet(raw: Mapping[str, Any]) -> DiscoveredItem | None:
    attributes = {
        "vpc_id": raw.get("VpcId"),
        "cidr_block": raw.get("CidrBlock"),
        "availability_zone": raw.get("AvailabilityZone"),
    }
    return _item("subnet", raw.get("SubnetId"), _name_tag(raw.get("Tags")), attributes)


def _security_group(raw: Mapping[str, Any]) -> DiscoveredItem | None:
    return _item("security_group", raw.get("GroupId"), raw.get("GroupName"), {"vpc_id": raw.get("VpcId")})


def _route_table(raw: Mapping[str, Any]) -> DiscoveredItem | None:
    return _item("route_table", raw.get("RouteTableId"), _name_tag(raw.get("Tags")), {"vpc_id": raw.get("VpcId")})


def _ami(raw: Mapping[str, Any]) -> DiscoveredItem | None:
    return _item("ami", raw.get("ImageId"), raw.get("Name"), {})


def _instance(raw: Mapping[str, Any]) -> DiscoveredItem | None:
    return _item("instance", raw.get("InstanceId"), _name_tag(raw.get("Tags")), {})


def _key_pair(raw: Mapping[str, Any]) -> DiscoveredItem | None:
    # Only the key pair id and its name. The fingerprint and any key material are never read into an item.
    # The name is user-chosen: _item drops a name that carries an account ID (R7), the item itself is kept.
    return _item("key_pair", raw.get("KeyPairId"), raw.get("KeyName"), {})


def _instance_profile(raw: Mapping[str, Any]) -> DiscoveredItem | None:
    roles = raw.get("Roles")
    role_name = None
    if isinstance(roles, list) and roles and isinstance(roles[0], Mapping):
        role_name = roles[0].get("RoleName")
    profile_name = raw.get("InstanceProfileName")
    # The profile name is the identifier as well as the name, so a profile whose name carries an account ID is
    # refused as a whole (counted as rejected). Only this converter does that; other identifiers are not names.
    if isinstance(profile_name, str) and _ACCOUNT_ID_IN_NAME_RE.search(profile_name) is not None:
        return None
    return _item("instance_profile", profile_name, profile_name, {"role_name": role_name})


@dataclass(frozen=True)
class _Spec:
    resource_type: str
    service: str
    operation: str  # pythonic client method name, used for the paginator
    api_operation: str  # CamelCase AWS operation name, checked against ALLOWED_OPERATIONS
    result_key: str
    convert: Callable[[Mapping[str, Any]], DiscoveredItem | None]
    kwargs: Mapping[str, Any] = field(default_factory=dict)
    nested_instances: bool = False
    paginated: bool = True  # EC2 DescribeKeyPairs has no pagination in botocore: one call, one page


def _build_specs(ami_name_pattern: str) -> tuple[_Spec, ...]:
    return (
        _Spec("vpc", "ec2", "describe_vpcs", "DescribeVpcs", "Vpcs", _vpc),
        _Spec("subnet", "ec2", "describe_subnets", "DescribeSubnets", "Subnets", _subnet),
        _Spec(
            "security_group",
            "ec2",
            "describe_security_groups",
            "DescribeSecurityGroups",
            "SecurityGroups",
            _security_group,
        ),
        _Spec("route_table", "ec2", "describe_route_tables", "DescribeRouteTables", "RouteTables", _route_table),
        _Spec(
            "ami",
            "ec2",
            "describe_images",
            "DescribeImages",
            "Images",
            _ami,
            kwargs={"Owners": ["self"], "Filters": [{"Name": "name", "Values": [ami_name_pattern]}]},
        ),
        _Spec(
            "instance",
            "ec2",
            "describe_instances",
            "DescribeInstances",
            "Reservations",
            _instance,
            kwargs={
                "Filters": [
                    {
                        "Name": "instance-state-name",
                        "Values": ["pending", "running", "shutting-down", "stopping", "stopped"],
                    }
                ]
            },
            nested_instances=True,
        ),
        _Spec(
            "instance_profile",
            "iam",
            "list_instance_profiles",
            "ListInstanceProfiles",
            "InstanceProfiles",
            _instance_profile,
        ),
        _Spec(
            "key_pair",
            "ec2",
            "describe_key_pairs",
            "DescribeKeyPairs",
            "KeyPairs",
            _key_pair,
            paginated=False,
        ),
    )


def collector_operations(ami_name_pattern: str = "sbe-*") -> frozenset[tuple[str, str]]:
    """The (service, AWS operation) pairs the collectors and the reference catalog call. Used by T-D2-08 to keep the
    allowlist exact."""
    inventory = {(spec.service, spec.api_operation) for spec in _build_specs(ami_name_pattern)}
    return frozenset(inventory | {(CATALOG_SERVICE, CATALOG_OPERATION)})


# GAP-6 rework (owner approval, docs/decisions.md): regional instance types are a reference catalog, not inventory.
# The catalog is read by its own collector below, never by a discovery run, and it stores no inventory row.
CATALOG_SERVICE: Final = "ec2"
CATALOG_OPERATION: Final = "DescribeInstanceTypes"
CATALOG_FILTERS: Final[list[dict[str, Any]]] = [{"Name": "current-generation", "Values": ["true"]}]


@dataclass(frozen=True)
class InstanceTypeEntry:
    name: str
    family: str


@dataclass(frozen=True)
class CatalogResult:
    """One catalog read for one region. A failed read returns no entries, so the caller keeps its last good cache."""

    status: str  # "succeeded" or "failed"
    error_code: str | None
    entries: tuple[InstanceTypeEntry, ...]


def collect_instance_type_catalog(session: Any, region: str, *, page_size: int | None = None) -> CatalogResult:
    """Current-generation instance type names of one region, read with the read-only client (DescribeInstanceTypes).
    The family is the part before the first dot. Only the name and the family leave this function."""
    validate_region(region)
    if page_size is not None and not 5 <= page_size <= 1000:
        raise DiscoveryConfigError("page size must be between 5 and 1000")
    client = create_read_only_client(session, CATALOG_SERVICE, region)
    pagination: dict[str, int] = {"PageSize": page_size} if page_size is not None else {}
    names: set[str] = set()
    try:
        for page in client.get_paginator("describe_instance_types").paginate(
            PaginationConfig=pagination, Filters=CATALOG_FILTERS
        ):
            for raw in page.get("InstanceTypes", []):
                name = raw.get("InstanceType")
                if isinstance(name, str) and _INSTANCE_TYPE_NAME_RE.fullmatch(name) is not None:
                    names.add(name)
    except ClientError as exc:
        return CatalogResult("failed", _client_error_code(exc), ())
    except NoCredentialsError:
        return CatalogResult("failed", "NoCredentials", ())
    except EndpointConnectionError:
        return CatalogResult("failed", "EndpointConnection", ())
    except BotoCoreError:
        return CatalogResult("failed", "SdkError", ())
    if not names:
        return CatalogResult("failed", "EmptyCatalog", ())
    entries = tuple(InstanceTypeEntry(name, name.split(".", 1)[0]) for name in sorted(names))
    return CatalogResult("succeeded", None, entries)


def _records(page: Mapping[str, Any], spec: _Spec) -> Iterator[Mapping[str, Any]]:
    for entry in page.get(spec.result_key, []):
        if spec.nested_instances:
            yield from entry.get("Instances", [])
        else:
            yield entry


def _client_error_code(exc: ClientError) -> str:
    code = str(exc.response.get("Error", {}).get("Code", ""))
    return code if _ERROR_CODE_RE.fullmatch(code) is not None else "UnknownError"


@dataclass
class _CollectorRun:
    resource_type: str
    pages: int = 0
    rejected: int = 0
    items: list[DiscoveredItem] = field(default_factory=list)
    error_code: str | None = None


def _pages(client: Any, spec: _Spec, page_size: int | None) -> Iterator[Mapping[str, Any]]:
    """Pages of one collector: paginated operations through the SDK paginator, the others in a single call."""
    if not spec.paginated:
        yield getattr(client, spec.operation)(**spec.kwargs)
        return
    pagination: dict[str, int] = {"PageSize": page_size} if page_size is not None else {}
    yield from client.get_paginator(spec.operation).paginate(PaginationConfig=pagination, **spec.kwargs)


def _run_collector(client: Any, spec: _Spec, page_size: int | None) -> _CollectorRun:
    run = _CollectorRun(spec.resource_type)
    try:
        for page in _pages(client, spec, page_size):
            run.pages += 1
            for raw in _records(page, spec):
                item = spec.convert(raw)
                if item is None:
                    run.rejected += 1
                else:
                    run.items.append(item)
    except ClientError as exc:
        run.error_code = _client_error_code(exc)
    except NoCredentialsError:
        run.error_code = "NoCredentials"
    except EndpointConnectionError:
        run.error_code = "EndpointConnection"
    except BotoCoreError:
        run.error_code = "SdkError"
    return run


def _summarize(runs: list[_CollectorRun]) -> AwsDiscoveryResult:
    outcomes = tuple(
        CollectorOutcome(r.resource_type, r.error_code is None, r.pages, r.rejected, r.error_code) for r in runs
    )
    first_error = next((r.error_code for r in runs if r.error_code is not None), None)
    if first_error is None:
        status, item_status = "succeeded", "unmanaged"
    elif any(r.pages > 0 for r in runs):
        status, item_status = "partial", "unverified"
    else:
        return AwsDiscoveryResult("failed", first_error, (), outcomes)
    items = sorted(
        (replace(item, status=item_status) for run in runs for item in run.items),
        key=lambda item: (item.resource_type, item.identifier),
    )
    return AwsDiscoveryResult(status, first_error, tuple(items), outcomes)


def discover_aws_inventory(
    session: Any,
    region: str,
    *,
    ami_name_pattern: str,
    page_size: int | None = None,
) -> AwsDiscoveryResult:
    """Run every collector through read-only clients and summarise the run. Performs no database access."""
    validate_region(region)
    if _AMI_PATTERN_RE.fullmatch(ami_name_pattern) is None:
        raise DiscoveryConfigError("AMI name pattern is malformed")
    if page_size is not None and not 5 <= page_size <= 1000:
        raise DiscoveryConfigError("page size must be between 5 and 1000")
    clients = {
        "ec2": create_read_only_client(session, "ec2", region),
        "iam": create_read_only_client(session, "iam", region),
    }
    runs = [_run_collector(clients[spec.service], spec, page_size) for spec in _build_specs(ami_name_pattern)]
    return _summarize(runs)
