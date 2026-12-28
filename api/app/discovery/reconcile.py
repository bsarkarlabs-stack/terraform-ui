"""Reconciliation of Terraform declarations with discovered AWS items (phase 02d, D.4).

Pure function: no database, no network, no boto3 call, no logging of values. The rules are the table in 02d D.4:

| Terraform resource | AWS resource matched | Status |
|---|---|---|
| Yes | Yes | deployed |
| Yes | No, and the AWS scan succeeded | not_deployed |
| Yes | No scan result (failed or partial) | unverified |
| No | Yes | unmanaged |
| No | No scan result | unverified |
| Any | Discovery run still running | pending |

Matching uses the identifier. When the identifier is unavailable (D4-1: Terraform state is not read in this stage),
the match falls back to the Name tag, and a Name shared by more than one AWS item is ambiguous: the status is
`unverified`, never `deployed`.

Two conservative readings of the table, both consistent with D.2-4 (a partial scan never yields `deployed`):
- A match from a `partial` scan is `unverified`. A match from a `succeeded` scan is `deployed`.
- An AWS item that matches no Terraform declaration is `unmanaged` only after a `succeeded` scan. After a `partial`
  or `failed` scan it is `unverified`, and while the run is `running` it is `pending`.
A scan type with no entry in the scan map is "no scan result".
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

SCAN_STATES: Final[frozenset[str]] = frozenset({"succeeded", "partial", "failed", "running"})
RECONCILED_STATUSES: Final[frozenset[str]] = frozenset(
    {"deployed", "not_deployed", "unverified", "unmanaged", "pending"}
)


@dataclass(frozen=True)
class TerraformDeclaration:
    resource_type: str
    name: str
    address: str
    identifier: str | None = None


@dataclass(frozen=True)
class AwsObservation:
    resource_type: str
    identifier: str
    name: str | None = None


@dataclass(frozen=True)
class ReconciledResource:
    origin: str  # "terraform" (declared in source) or "aws" (found in the account only)
    resource_type: str
    address: str | None
    identifier: str | None
    status: str


def _matches(declaration: TerraformDeclaration, observation: AwsObservation) -> bool:
    """Identifier match when the declaration has one; otherwise the Name tag equals the declared resource name."""
    if observation.resource_type != declaration.resource_type:
        return False
    if declaration.identifier is not None:
        return observation.identifier == declaration.identifier
    return observation.name is not None and observation.name == declaration.name


def reconcile(
    declarations: Sequence[TerraformDeclaration],
    observations: Sequence[AwsObservation],
    scan_states: Mapping[str, str],
) -> tuple[ReconciledResource, ...]:
    """One status per Terraform declaration, plus one `unmanaged`/`unverified`/`pending` per unmatched AWS item.

    `scan_states` maps a resource type to the state of its scan (`succeeded`, `partial`, `failed` or `running`).
    A type missing from the map has no scan result.
    """
    for given in scan_states.values():
        if given not in SCAN_STATES:
            raise ValueError("unknown scan state")

    matched: set[tuple[str, str]] = set()
    results: list[ReconciledResource] = []

    for declaration in declarations:
        state = scan_states.get(declaration.resource_type)
        candidates = [obs for obs in observations if _matches(declaration, obs)]
        identifier = declaration.identifier
        if state == "running":
            status = "pending"
            # Items are still being collected, so nothing is claimed as matched or unmanaged for this run.
            matched.update((obs.resource_type, obs.identifier) for obs in candidates)
        elif declaration.identifier is None and len(candidates) > 1:
            # An ambiguous Name tag never proves a deployment.
            status = "unverified"
            matched.update((obs.resource_type, obs.identifier) for obs in candidates)
        elif len(candidates) == 1:
            found = candidates[0]
            matched.add((found.resource_type, found.identifier))
            identifier = found.identifier
            status = "deployed" if state == "succeeded" else "unverified"
        elif len(candidates) == 0:
            status = "not_deployed" if state == "succeeded" else "unverified"
        else:
            # Several items with the same identifier cannot happen in one scan; treat it as ambiguous.
            status = "unverified"
            matched.update((obs.resource_type, obs.identifier) for obs in candidates)
        results.append(
            ReconciledResource(
                origin="terraform",
                resource_type=declaration.resource_type,
                address=declaration.address,
                identifier=identifier,
                status=status,
            )
        )

    for obs in observations:
        if (obs.resource_type, obs.identifier) in matched:
            continue
        state = scan_states.get(obs.resource_type)
        if state == "running":
            status = "pending"
        elif state == "succeeded":
            status = "unmanaged"
        else:
            status = "unverified"
        results.append(
            ReconciledResource(
                origin="aws",
                resource_type=obs.resource_type,
                address=None,
                identifier=obs.identifier,
                status=status,
            )
        )

    return tuple(sorted(results, key=lambda r: (r.resource_type, r.address or "", r.identifier or "")))
