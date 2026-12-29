"""Verified-identity gate for inventory statuses (DEF-10, owner decision S4 option D, docs/decisions.md item 8).

Pure rules, no I/O. Every inventory read path (list, get, agent read, selectors, import eligibility and the modify
reference check) calls `effective_status` once per row, so the same stored row gets the same answer everywhere.

S4 separates the two kinds of evidence (docs/decisions.md item 8):
- `deployed` and `not_deployed` are AWS observations. They are shown only when the discovery run that observed the item
  succeeded. Otherwise the status is `not_verified`. Absence is not evidence.
- `managed` is the Terraform ownership. It is shown only for a Git-defined item: a stack and a Terraform address, from a
  complete source scan (`source_status` ok). It does not depend on the AWS run. An AWS-only item is never managed.
  Names and tags are hints only and never reach this function.
- `unmanaged`, `unknown`, `not_verified` and `pending` are kept as stored.

The gate only lowers a status. It never raises one, and it never changes the stored row.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

DEPLOYED: Final = "deployed"
NOT_DEPLOYED: Final = "not_deployed"
MANAGED: Final = "managed"
NOT_VERIFIED: Final = "not_verified"

RUN_NOT_SUCCEEDED: Final = "run_not_succeeded"
NO_VERIFIED_IDENTITY: Final = "no_verified_identity"

SUCCEEDED_RUN: Final = "succeeded"


@dataclass(frozen=True)
class EffectiveStatus:
    deployment_status: str
    deployment_reason: str | None
    ownership_status: str
    ownership_reason: str | None


def effective_status(
    *,
    deployment_status: str,
    ownership_status: str,
    source_status: str,
    stack: str | None,
    terraform_address: str | None,
    run_status: str | None,
) -> EffectiveStatus:
    """Return the status a reader may show for one stored inventory row (DEF-10 gate).

    `run_status` is the status of the discovery run that observed the row (None when there is none).
    """
    run_succeeded = run_status == SUCCEEDED_RUN

    deployment, deployment_reason = deployment_status, None
    if deployment_status in (DEPLOYED, NOT_DEPLOYED) and not run_succeeded:
        deployment, deployment_reason = NOT_VERIFIED, RUN_NOT_SUCCEEDED

    ownership, ownership_reason = ownership_status, None
    if ownership_status == MANAGED:
        source_identity = source_status == "ok" and bool(stack) and bool(terraform_address)
        if not source_identity:
            ownership, ownership_reason = NOT_VERIFIED, NO_VERIFIED_IDENTITY

    return EffectiveStatus(
        deployment_status=deployment,
        deployment_reason=deployment_reason,
        ownership_status=ownership,
        ownership_reason=ownership_reason,
    )
