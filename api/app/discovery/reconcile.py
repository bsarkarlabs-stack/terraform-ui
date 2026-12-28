"""Reconciliation of Terraform declarations with discovered AWS items (phase 02d, D.4).

Pure function: no database, no network, no boto3 call, no logging of values.

Every row carries three separate status fields. They are never merged into one:
- `source_status`: the Terraform source scan of the row's stack: ok, partial, failed or not_run. An AWS-only row has
  no stack, so it carries the aggregate over all stacks given (failed beats not_run, not_run beats partial, partial
  beats ok; no stacks is not_run). While the AWS scan runs, every field is pending.
- `deployment_status`: deployed, not_deployed, unknown or not_verified. Whether the resource exists in AWS.
- `ownership_status`: managed (declared in Terraform), unmanaged (found in AWS, not declared), unknown or not_verified.

Scope: a project, a target, an account reference, a region. Every record must carry the scope the call is made for,
or the call is refused. The AWS scan carries the scope it covered. A scan of another scope covers nothing here.

Identity: a row is matched only on a verified identity: the cloud resource identifier from AWS together with the
declared stack and address. A declaration without an identifier has no verified identity (Terraform state is not read
in this stage). A Name tag is a hint only: a unique Name match gives at most `not_verified`, and a Name shared by more
than one AWS item is ambiguous and gives `not_verified`, never `deployed`. One cloud identifier claimed by two
declarations is ambiguous too.

Rules (the table in 02d D.4 is the summary):
1. A declaration whose verified identifier matches one item: deployed after a succeeded AWS scan that covers its
   scope, not_verified after a partial scan. Ownership is managed.
2. not_deployed needs all of: source_status ok, a succeeded AWS scan covering the declaration's project, target,
   account and region, and a verified identifier for the declaration (stack and address plus the cloud id). If any of
   these is missing after a scan ran, the result is not_verified. With no scan result at all (failed or missing), the
   result is unknown. A Name tag alone never gives not_deployed.
3. A partial AWS scan gives not_verified, never deployed or not_deployed.
4. An AWS item that no declaration matches is unmanaged only when the AWS scan succeeded and every Terraform source is
   ok. If the Terraform source is failed or not_run, ownership is unknown, never unmanaged. A partial source or a
   partial AWS scan gives not_verified.
5. A running AWS scan gives pending on all three fields for its items.
A scan type with no entry in the AWS scan has no scan result. A stack with no entry has source not_run.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

AWS_SCAN_STATES: Final[frozenset[str]] = frozenset({"succeeded", "partial", "failed", "running"})
SOURCE_SCAN_STATES: Final[frozenset[str]] = frozenset({"ok", "partial", "failed", "not_run"})
SOURCE_STATUSES: Final[frozenset[str]] = SOURCE_SCAN_STATES | {"pending"}
DEPLOYMENT_STATUSES: Final[frozenset[str]] = frozenset(
    {"deployed", "not_deployed", "unknown", "not_verified", "pending"}
)
OWNERSHIP_STATUSES: Final[frozenset[str]] = frozenset({"managed", "unmanaged", "unknown", "not_verified", "pending"})


@dataclass(frozen=True)
class ReconcileScope:
    project_id: str
    target_id: str
    account_ref: str
    region: str


@dataclass(frozen=True)
class TerraformDeclaration:
    scope: ReconcileScope
    stack: str
    resource_type: str
    name: str
    address: str
    identifier: str | None = None  # a verified cloud resource identifier only; None means no verified identity


@dataclass(frozen=True)
class AwsObservation:
    scope: ReconcileScope
    resource_type: str
    identifier: str
    name: str | None = None  # a hint only, never identity


@dataclass(frozen=True)
class AwsScan:
    """The per-type states of one AWS discovery run, and the scope that run covered."""

    scope: ReconcileScope
    states: Mapping[str, str]  # resource type -> succeeded, partial, failed or running


@dataclass(frozen=True)
class ReconciledResource:
    origin: str  # "terraform" (declared in source) or "aws" (found in the account)
    resource_type: str
    stack: str | None
    address: str | None
    identifier: str | None
    source_status: str
    deployment_status: str
    ownership_status: str


def _check_states(aws_scan: AwsScan, source_scan: Mapping[str, str]) -> None:
    if any(state not in AWS_SCAN_STATES for state in aws_scan.states.values()):
        raise ValueError("unknown AWS scan state")
    if any(state not in SOURCE_SCAN_STATES for state in source_scan.values()):
        raise ValueError("unknown source scan state")


def _check_scope(expected: ReconcileScope, record: ReconcileScope) -> None:
    if record != expected:
        raise ValueError("record is outside the reconcile scope")


def _aggregate_source(source_scan: Mapping[str, str]) -> str:
    values = set(source_scan.values())
    if not values:
        return "not_run"
    for state in ("failed", "not_run", "partial"):
        if state in values:
            return state
    return "ok"


def _is_candidate(declaration: TerraformDeclaration, observation: AwsObservation) -> bool:
    if observation.resource_type != declaration.resource_type:
        return False
    if declaration.identifier is not None:
        return observation.identifier == declaration.identifier
    # Name tag: a hint only. It can give at most not_verified (see the rules above).
    return observation.name is not None and observation.name == declaration.name


def _absent_deployment(declaration: TerraformDeclaration, aws_state: str | None, covered: bool, source: str) -> str:
    """No candidate matched. Only the four conditions of rule 2 can prove not_deployed."""
    if aws_state in (None, "failed"):
        return "unknown"
    if aws_state == "partial":
        return "not_verified"
    # A succeeded scan ran. It proves absence only for this scope, from an ok source, for a verified identity.
    if covered and source == "ok" and declaration.identifier is not None:
        return "not_deployed"
    return "not_verified"


def _unmatched_ownership(aws_state: str | None, source_all: str) -> str:
    if source_all in ("failed", "not_run") or aws_state not in ("succeeded", "partial"):
        return "unknown"
    if aws_state == "partial" or source_all == "partial":
        return "not_verified"
    return "unmanaged"


def reconcile(
    scope: ReconcileScope,
    declarations: Sequence[TerraformDeclaration],
    observations: Sequence[AwsObservation],
    aws_scan: AwsScan,
    source_scan: Mapping[str, str],
) -> tuple[ReconciledResource, ...]:
    """One row per Terraform declaration and one row per AWS item that no declaration matched on verified identity.

    `aws_scan` holds the AWS states and the scope they cover. `source_scan` maps a stack to its Terraform source state
    (ok, partial, failed or not_run).
    """
    _check_states(aws_scan, source_scan)
    for declaration in declarations:
        _check_scope(scope, declaration.scope)
    for observation in observations:
        _check_scope(scope, observation.scope)

    covered = aws_scan.scope == scope
    states = aws_scan.states
    claims = Counter((d.resource_type, d.identifier) for d in declarations if d.identifier is not None)
    source_all = _aggregate_source(source_scan)
    identity_matched: set[int] = set()
    weak: set[int] = set()
    results: list[ReconciledResource] = []

    for declaration in declarations:
        aws_state = states.get(declaration.resource_type)
        source_status = source_scan.get(declaration.stack, "not_run")
        indexes = [i for i, obs in enumerate(observations) if _is_candidate(declaration, obs)]
        verified = (
            declaration.identifier is not None
            and len(indexes) == 1
            and claims[(declaration.resource_type, declaration.identifier)] == 1
        )
        identifier = declaration.identifier
        if verified:
            identity_matched.add(indexes[0])
            identifier = observations[indexes[0]].identifier
        elif indexes:
            weak.update(indexes)

        if aws_state == "running":
            deployment, ownership, source_status = "pending", "pending", "pending"
        elif verified:
            deployment = "deployed" if aws_state == "succeeded" and covered else "not_verified"
            ownership = "managed"
        elif indexes:
            deployment, ownership = "not_verified", "managed"
        else:
            deployment = _absent_deployment(declaration, aws_state, covered, source_status)
            ownership = "managed"
        results.append(
            ReconciledResource(
                origin="terraform",
                resource_type=declaration.resource_type,
                stack=declaration.stack,
                address=declaration.address,
                identifier=identifier,
                source_status=source_status,
                deployment_status=deployment,
                ownership_status=ownership,
            )
        )

    for index, observation in enumerate(observations):
        if index in identity_matched:
            continue
        aws_state = states.get(observation.resource_type)
        if aws_state == "running":
            deployment, ownership, source_status = "pending", "pending", "pending"
        else:
            source_status = source_all
            if index in weak:
                deployment, ownership = "not_verified", "not_verified"
            else:
                if aws_state == "partial" or (aws_state == "succeeded" and not covered):
                    deployment = "not_verified"
                elif aws_state == "succeeded":
                    deployment = "deployed"
                else:
                    deployment = "unknown"
                ownership = _unmatched_ownership(aws_state if covered else None, source_all)
        results.append(
            ReconciledResource(
                origin="aws",
                resource_type=observation.resource_type,
                stack=None,
                address=None,
                identifier=observation.identifier,
                source_status=source_status,
                deployment_status=deployment,
                ownership_status=ownership,
            )
        )

    return tuple(
        sorted(
            results,
            key=lambda r: (r.origin, r.resource_type, r.stack or "", r.address or "", r.identifier or ""),
        )
    )
