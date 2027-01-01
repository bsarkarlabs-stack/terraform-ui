"""Simulated saved plan (G02/G04): the facts a plan is made from, digests, sanitized summary and stale rules.

Pure functions only: no database, no network, no Terraform, no state read. Every output is labelled simulated. The raw
plan artifact is a server-side document: callers store it and never return it. The API and the UI get only the
sanitized summary (four counts, changed resource kinds, the digests) and the fixed stale reason.

A plan binds: the source commit and its base SHA, the target, the state identity (a reference name), the request inputs
(operation, resource type, configuration) and the plan digest over all of them. Any change to one of them makes the
plan stale, and an approval of a stale plan is refused.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

SIMULATED = True
PLAN_TTL = timedelta(hours=24)
# The reasons a plan stops applying. "expired" is checked last and is a plan state, not a change of source.
# The version of the rules that make a plan (G04). A change to these rules changes the plan digest, so every plan made
# under older rules is stale and needs a new plan and a new approval.
PLAN_POLICY_VERSION = "simulated-plan-v1"

STALE_REASONS = (
    "superseded",
    "source_changed",
    "target_changed",
    "state_changed",
    "policy_changed",
    "inputs_changed",
)
RUN_FAILURE_REASONS = ("unsupported_operation", "protected_automation_not_connected")


class PlanRunFailed(Exception):
    """A technical failure of the plan run. It is not a rejection: no approval is recorded for it."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class PlanSource:
    """Everything a simulated plan run reads from the request. No secret, no state value, no account number."""

    request_code: str
    operation: str
    resource_type: str
    configuration: dict[str, Any]
    target_id: str
    state_key_ref: str
    local_commit_id: str
    commit_sha: str
    base_sha: str


@dataclass(frozen=True)
class SimulatedPlan:
    inputs_digest: str
    plan_digest: str
    counts: dict[str, int]
    resource_kinds: tuple[str, ...]
    artifact: dict[str, Any] = field(repr=False)  # raw, server only
    summary: dict[str, Any]  # sanitized: what the API and the UI may show


@dataclass(frozen=True)
class PlanBinding:
    """The values an approval is bound to. Used for the stored plan and for the current request."""

    commit_sha: str
    target_id: str
    state_key_ref: str
    inputs_digest: str
    policy_version: str = PLAN_POLICY_VERSION


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def inputs_digest(operation: str, resource_type: str, configuration: dict[str, Any]) -> str:
    """Digest of what the request asks for. A change of any of the three makes a plan stale."""
    return _digest({"operation": operation, "resource_type": resource_type, "configuration": configuration})


def counts_for(operation: str) -> dict[str, int]:
    """The simulated counts. A create adds one resource, a modify changes one; nothing is replaced or destroyed."""
    if operation == "create":
        return {"create": 1, "change": 0, "replace": 0, "destroy": 0}
    if operation == "modify":
        return {"create": 0, "change": 1, "replace": 0, "destroy": 0}
    raise PlanRunFailed("unsupported_operation")


def build_simulated_plan(source: PlanSource) -> SimulatedPlan:
    """Build the simulated plan from the source. Raises PlanRunFailed when the run cannot complete."""
    counts = counts_for(source.operation)
    inputs = inputs_digest(source.operation, source.resource_type, source.configuration)
    artifact = {
        "simulated": SIMULATED,
        "request": source.request_code,
        "commit_sha": source.commit_sha,
        "base_sha": source.base_sha,
        "target_id": source.target_id,
        "state_key_ref": source.state_key_ref,
        "inputs_digest": inputs,
        "counts": counts,
        "resource_kinds": [source.resource_type],
        "policy_version": PLAN_POLICY_VERSION,
    }
    plan_digest = _digest(artifact)
    summary = {
        **counts,
        "resource_kinds": [source.resource_type],
        "inputs_digest": inputs,
        "policy_version": PLAN_POLICY_VERSION,
        "simulated": SIMULATED,
    }
    return SimulatedPlan(
        inputs_digest=inputs,
        plan_digest=plan_digest,
        counts=counts,
        resource_kinds=(source.resource_type,),
        artifact=artifact,
        summary=summary,
    )


def dispatch_key(local_commit_id: str, inputs: str, attempt: int) -> str:
    """The run's dispatch key. Unique per project, so a retry cannot create a second run for one attempt."""
    return f"plan:{local_commit_id}:{inputs}:{attempt}"


def stale_reason(
    stored: PlanBinding,
    current: PlanBinding | None,
    *,
    is_latest: bool,
) -> str | None:
    """The fixed reason the stored plan no longer applies, or None when it still matches the request."""
    if not is_latest:
        return "superseded"
    if current is None:
        return "source_changed"
    if stored.commit_sha != current.commit_sha:
        return "source_changed"
    if stored.target_id != current.target_id:
        return "target_changed"
    if stored.state_key_ref != current.state_key_ref:
        return "state_changed"
    if stored.policy_version != current.policy_version:
        return "policy_changed"
    if stored.inputs_digest != current.inputs_digest:
        return "inputs_changed"
    return None


def is_expired(expires_at: datetime, now: datetime) -> bool:
    return now >= expires_at
