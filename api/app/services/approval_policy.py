"""Saved-plan metadata, independent approval policy and apply-time binding (G02). Pure domain logic.

No database, network, Cursor, GitHub, AWS or Terraform call. Stored plan content never reaches this module: a plan is
its digest, its commit and four integer counts. The database tables (plan_records, approvals) mirror these fields.

The rules live in two pure functions, decision_refusal and apply_refusal. The in-memory ledger below and the database
adapter (approval_db.py) both call them, so both paths apply the same rules.

Rules:
- Default deny. A target with no listed approver accepts no decision.
- The approver is a human principal with the approver role, listed for that target, and not the requester. An agent
  principal (Claude, Cursor or a second AI persona) can never approve.
- A decision is written once per plan and never changed. A newer plan for the same request supersedes older ones.
- An approval is bound to request, target, backend, source commit, saved plan digest and expiry. Any change refuses it.
- An approval is used once. A refused check consumes nothing.

Refusals carry a fixed reason code. They never quote a digest, a commit or a plan value.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

APPROVER_ROLE = "approver"
HUMAN_KIND = "human"
DECISIONS = frozenset({"approved", "rejected"})
APPROVAL_TTL = timedelta(minutes=30)
REASON_LIMIT = 200
_SHA256 = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")


class ApprovalRefused(Exception):
    """A refused decision or apply. `reason` is a fixed code, safe to show and to store."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Principal:
    user_id: str
    kind: str  # HUMAN_KIND, or an agent kind such as "agent"
    roles: frozenset[str]


@dataclass(frozen=True)
class PlanSummary:
    create: int
    change: int
    replace: int
    destroy: int

    def __post_init__(self) -> None:
        for name in ("create", "change", "replace", "destroy"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0 or value > 10_000:
                raise ValueError(f"plan count {name} is outside 0..10000")


@dataclass(frozen=True)
class SavedPlan:
    plan_id: str
    request_id: str
    target_id: str
    backend: str
    commit_sha: str
    plan_sha256: str
    requester_id: str
    summary: PlanSummary
    created_at: datetime
    expires_at: datetime

    def __post_init__(self) -> None:
        if not self.plan_id or not self.request_id or not self.target_id or not self.backend or not self.requester_id:
            raise ValueError("a saved plan needs an id, request, target, backend and requester")
        if not _COMMIT.fullmatch(self.commit_sha):
            raise ValueError("commit_sha must be a 40-character lowercase hex id")
        if not _SHA256.fullmatch(self.plan_sha256):
            raise ValueError("plan_sha256 must be a 64-character lowercase hex digest")
        if self.expires_at <= self.created_at:
            raise ValueError("a saved plan must expire after it was created")


@dataclass(frozen=True)
class Approval:
    approval_id: str
    plan: SavedPlan
    approver_id: str
    decision: str
    decided_at: datetime
    expires_at: datetime
    reason: str


@dataclass(frozen=True)
class ApprovalPolicy:
    """Who may decide, per target. Empty by default, so nobody may decide until a target lists an approver."""

    approvers_by_target: Mapping[str, frozenset[str]]

    def permits(self, plan: SavedPlan, approver: Principal) -> bool:
        if approver.user_id == plan.requester_id:
            return False
        if approver.kind != HUMAN_KIND or APPROVER_ROLE not in approver.roles:
            return False
        return approver.user_id in self.approvers_by_target.get(plan.target_id, frozenset())


@dataclass(frozen=True)
class DecisionFacts:
    """What the platform knows about one decision attempt. Read by the ledger or by the database adapter."""

    decision: str
    now: datetime
    plan_known: bool
    plan_expires_at: datetime | None
    is_latest_plan: bool
    already_decided: bool
    requester_id: str | None
    approver: Principal | None
    approver_permitted: bool


def decision_refusal(facts: DecisionFacts) -> str | None:
    """The fixed reason a decision is refused, or None when it may be recorded. Checks run in this order."""
    if facts.decision not in DECISIONS:
        return "invalid_decision"
    if not facts.plan_known or facts.plan_expires_at is None:
        return "unknown_plan"
    if not facts.is_latest_plan:
        return "plan_superseded"
    if facts.now >= facts.plan_expires_at:
        return "plan_expired"
    if facts.already_decided:
        return "already_decided"
    if facts.approver is not None and facts.approver.user_id == facts.requester_id:
        return "self_approval"
    if facts.approver is None or not facts.approver_permitted:
        return "not_an_independent_approver"
    return None


@dataclass(frozen=True)
class ApplyContext:
    """What the apply is about to use, read from the platform at the moment of the apply."""

    request_id: str
    target_id: str
    backend: str
    commit_sha: str
    plan_sha256: str
    now: datetime


def apply_refusal(
    approval: Approval | None, context: ApplyContext, *, is_latest_plan: bool, consumed: bool
) -> str | None:
    """The fixed reason an apply may not use this approval, or None. Checks run in this order."""
    if approval is None or approval.decision != "approved":
        return "not_approved"
    plan = approval.plan
    if plan.request_id != context.request_id:
        return "wrong_request"
    if plan.target_id != context.target_id:
        return "wrong_target"
    if plan.backend != context.backend:
        return "wrong_backend"
    if plan.plan_sha256 != context.plan_sha256:
        return "replaced_artifact"
    if plan.commit_sha != context.commit_sha:
        return "stale_commit"
    if context.now >= approval.expires_at:
        return "approval_expired"
    if not is_latest_plan:
        return "plan_superseded"
    if consumed:
        return "replayed"
    return None


class ApprovalLedger:
    """Thread-safe in-memory record of saved plans, decisions and used approvals. The reference for the rules."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._plans: dict[str, SavedPlan] = {}
        self._latest: dict[str, str] = {}  # request_id -> plan_id of the newest plan
        self._approvals: dict[str, Approval] = {}  # plan_id -> the one decision for that plan
        self._consumed: set[str] = set()

    def add_plan(self, plan: SavedPlan) -> None:
        with self._lock:
            if plan.plan_id in self._plans:
                raise ApprovalRefused("duplicate_plan")
            self._plans[plan.plan_id] = plan
            self._latest[plan.request_id] = plan.plan_id  # every older plan of the request is superseded

    def is_latest(self, plan: SavedPlan) -> bool:
        with self._lock:
            return self._latest.get(plan.request_id) == plan.plan_id

    def is_consumed(self, approval: Approval) -> bool:
        with self._lock:
            return approval.approval_id in self._consumed

    def record_decision(
        self,
        plan_id: str,
        approver: Principal,
        decision: str,
        policy: ApprovalPolicy,
        now: datetime,
        reason: str = "",
    ) -> Approval:
        with self._lock:
            plan = self._plans.get(plan_id)
            facts = DecisionFacts(
                decision=decision,
                now=now,
                plan_known=plan is not None,
                plan_expires_at=None if plan is None else plan.expires_at,
                is_latest_plan=plan is not None and self._latest.get(plan.request_id) == plan_id,
                already_decided=plan_id in self._approvals,
                requester_id=None if plan is None else plan.requester_id,
                approver=approver,
                approver_permitted=plan is not None and policy.permits(plan, approver),
            )
            refusal = decision_refusal(facts)
            if refusal is not None or plan is None:
                raise ApprovalRefused(refusal or "unknown_plan")
            approval = Approval(
                approval_id=f"appr-{len(self._approvals) + 1:06d}",
                plan=plan,
                approver_id=approver.user_id,
                decision=decision,
                decided_at=now,
                expires_at=min(plan.expires_at, now + APPROVAL_TTL),
                reason=reason[:REASON_LIMIT],
            )
            self._approvals[plan_id] = approval
            return approval

    def consume(self, approval: Approval) -> None:
        """Use the approval once. Refused when its plan is no longer the newest of its request, or when it was used."""
        with self._lock:
            if self._latest.get(approval.plan.request_id) != approval.plan.plan_id:
                raise ApprovalRefused("plan_superseded")
            if approval.approval_id in self._consumed:
                raise ApprovalRefused("replayed")
            self._consumed.add(approval.approval_id)


def check_apply(approval: Approval | None, context: ApplyContext, ledger: ApprovalLedger) -> Approval:
    """Allow one apply of the approved plan, or refuse with a fixed reason. Uses the approval only on success."""
    refusal = apply_refusal(
        approval,
        context,
        is_latest_plan=approval is not None and ledger.is_latest(approval.plan),
        consumed=approval is not None and ledger.is_consumed(approval),
    )
    if refusal is not None or approval is None:
        raise ApprovalRefused(refusal or "not_approved")
    ledger.consume(approval)  # re-checks supersession and replay under the lock, then records the single use
    return approval
