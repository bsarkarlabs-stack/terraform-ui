"""T-G02 (approval binding, simulated): test-only identities, no database, no workflow, no network.

Refused: requester self-approval, wrong approver, agent approver, replaced artifact, stale commit, wrong backend,
wrong target, wrong request, expiry, replay, superseded plan and a second decision. A new plan needs a new approval.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.services.approval_policy import (
    APPROVAL_TTL,
    ApplyContext,
    ApprovalLedger,
    ApprovalPolicy,
    ApprovalRefused,
    PlanSummary,
    Principal,
    SavedPlan,
    check_apply,
)

# Test-only identities. They are not accounts and represent no real person or agent.
REQUESTER = Principal("test-requester", "human", frozenset({"requester"}))
APPROVER = Principal("test-approver", "human", frozenset({"approver"}))
SECOND_APPROVER = Principal("test-approver-2", "human", frozenset({"approver"}))
AGENT_WITH_ROLE = Principal("test-agent", "agent", frozenset({"approver"}))
VIEWER_APPROVER = Principal("test-viewer", "human", frozenset({"viewer"}))

TARGET = "target-test-1"
BACKEND = "backend-test-1"
COMMIT = "a" * 40
OTHER_COMMIT = "b" * 40
DIGEST = "1" * 64
OTHER_DIGEST = "2" * 64
T0 = datetime(2030, 1, 1, tzinfo=UTC)
POLICY = ApprovalPolicy({TARGET: frozenset({APPROVER.user_id, SECOND_APPROVER.user_id, AGENT_WITH_ROLE.user_id})})


def plan(plan_id: str = "plan-1", digest: str = DIGEST, commit: str = COMMIT, minutes: int = 120) -> SavedPlan:
    return SavedPlan(
        plan_id=plan_id,
        request_id="req-0201",
        target_id=TARGET,
        backend=BACKEND,
        commit_sha=commit,
        plan_sha256=digest,
        requester_id=REQUESTER.user_id,
        summary=PlanSummary(create=1, change=0, replace=0, destroy=0),
        created_at=T0,
        expires_at=T0 + timedelta(minutes=minutes),
    )


def context(now: datetime = T0 + timedelta(minutes=1), **changes: str) -> ApplyContext:
    values = {
        "request_id": "req-0201",
        "target_id": TARGET,
        "backend": BACKEND,
        "commit_sha": COMMIT,
        "plan_sha256": DIGEST,
        "now": now,
    }
    values.update(changes)
    return ApplyContext(**values)  # type: ignore[arg-type]


def approved(ledger: ApprovalLedger, saved: SavedPlan | None = None, approver: Principal = APPROVER):  # type: ignore[no-untyped-def]
    saved = saved or plan()
    ledger.add_plan(saved)
    return ledger.record_decision(saved.plan_id, approver, "approved", POLICY, T0 + timedelta(minutes=1))


def refusal_of(action) -> str:  # type: ignore[no-untyped-def]
    with pytest.raises(ApprovalRefused) as info:
        action()
    return info.value.reason


def test_an_independent_approver_can_approve_and_the_apply_passes_once() -> None:
    ledger = ApprovalLedger()
    approval = approved(ledger)
    assert approval.decision == "approved"
    assert approval.approver_id == APPROVER.user_id
    assert check_apply(approval, context(), ledger) is approval


def test_requester_cannot_approve_their_own_plan() -> None:
    ledger = ApprovalLedger()
    ledger.add_plan(plan())
    policy = ApprovalPolicy({TARGET: frozenset({REQUESTER.user_id})})  # even if listed, the requester is refused
    assert refusal_of(lambda: ledger.record_decision("plan-1", REQUESTER, "approved", policy, T0)) == "self_approval"


def test_approver_outside_the_target_list_is_refused_by_default() -> None:
    ledger = ApprovalLedger()
    ledger.add_plan(plan())
    empty_policy = ApprovalPolicy({})  # default deny: no target lists an approver
    reason = refusal_of(lambda: ledger.record_decision("plan-1", APPROVER, "approved", empty_policy, T0))
    assert reason == "not_an_independent_approver"


def test_principal_without_the_approver_role_is_refused() -> None:
    ledger = ApprovalLedger()
    ledger.add_plan(plan())
    policy = ApprovalPolicy({TARGET: frozenset({VIEWER_APPROVER.user_id})})
    reason = refusal_of(lambda: ledger.record_decision("plan-1", VIEWER_APPROVER, "approved", policy, T0))
    assert reason == "not_an_independent_approver"


def test_agent_identity_cannot_approve_even_with_role_and_listing() -> None:
    ledger = ApprovalLedger()
    ledger.add_plan(plan())
    reason = refusal_of(lambda: ledger.record_decision("plan-1", AGENT_WITH_ROLE, "approved", POLICY, T0))
    assert reason == "not_an_independent_approver"


def test_decision_is_written_once_per_plan() -> None:
    ledger = ApprovalLedger()
    ledger.add_plan(plan())
    ledger.record_decision("plan-1", APPROVER, "rejected", POLICY, T0 + timedelta(minutes=1))
    reason = refusal_of(
        lambda: ledger.record_decision("plan-1", SECOND_APPROVER, "approved", POLICY, T0 + timedelta(minutes=2))
    )
    assert reason == "already_decided"


def test_rejected_decision_never_allows_apply() -> None:
    ledger = ApprovalLedger()
    ledger.add_plan(plan())
    rejected = ledger.record_decision("plan-1", APPROVER, "rejected", POLICY, T0 + timedelta(minutes=1))
    assert refusal_of(lambda: check_apply(rejected, context(), ledger)) == "not_approved"
    assert refusal_of(lambda: check_apply(None, context(), ledger)) == "not_approved"


def test_replaced_artifact_is_refused_and_a_new_plan_needs_a_new_approval() -> None:
    ledger = ApprovalLedger()
    old = approved(ledger)
    assert refusal_of(lambda: check_apply(old, context(plan_sha256=OTHER_DIGEST), ledger)) == "replaced_artifact"
    ledger.add_plan(plan(plan_id="plan-2", digest=OTHER_DIGEST))  # a new plan supersedes the approved one
    assert refusal_of(lambda: check_apply(old, context(plan_sha256=DIGEST), ledger)) == "plan_superseded"
    reason = refusal_of(
        lambda: ledger.record_decision("plan-1", SECOND_APPROVER, "approved", POLICY, T0 + timedelta(minutes=2))
    )
    assert reason == "plan_superseded"  # nobody can approve the old plan any more


def test_stale_commit_is_refused() -> None:
    ledger = ApprovalLedger()
    approval = approved(ledger)
    assert refusal_of(lambda: check_apply(approval, context(commit_sha=OTHER_COMMIT), ledger)) == "stale_commit"


def test_wrong_backend_target_or_request_is_refused() -> None:
    ledger = ApprovalLedger()
    approval = approved(ledger)
    assert refusal_of(lambda: check_apply(approval, context(backend="backend-test-2"), ledger)) == "wrong_backend"
    assert refusal_of(lambda: check_apply(approval, context(target_id="target-test-2"), ledger)) == "wrong_target"
    assert refusal_of(lambda: check_apply(approval, context(request_id="req-0202"), ledger)) == "wrong_request"


def test_expired_approval_is_refused() -> None:
    ledger = ApprovalLedger()
    approval = approved(ledger)
    late = approval.expires_at
    assert refusal_of(lambda: check_apply(approval, context(now=late), ledger)) == "approval_expired"


def test_approval_never_outlives_the_plan_or_the_ttl() -> None:
    ledger = ApprovalLedger()
    short = plan(minutes=5)
    ledger.add_plan(short)
    approval = ledger.record_decision("plan-1", APPROVER, "approved", POLICY, T0 + timedelta(minutes=1))
    assert approval.expires_at == short.expires_at
    long = plan(plan_id="plan-2", digest=OTHER_DIGEST, minutes=600)
    ledger.add_plan(long)
    approval_two = ledger.record_decision("plan-2", SECOND_APPROVER, "approved", POLICY, T0)
    assert approval_two.expires_at == T0 + APPROVAL_TTL


def test_replay_of_a_used_approval_is_refused() -> None:
    ledger = ApprovalLedger()
    approval = approved(ledger)
    check_apply(approval, context(), ledger)
    assert refusal_of(lambda: check_apply(approval, context(), ledger)) == "replayed"


def test_refused_check_consumes_nothing() -> None:
    ledger = ApprovalLedger()
    approval = approved(ledger)
    assert refusal_of(lambda: check_apply(approval, context(commit_sha=OTHER_COMMIT), ledger)) == "stale_commit"
    assert check_apply(approval, context(), ledger) is approval  # still usable with the right binding


def test_saved_plan_metadata_is_validated() -> None:
    with pytest.raises(ValueError):
        plan(commit="not-a-commit")
    with pytest.raises(ValueError):
        plan(digest="ABC")
    with pytest.raises(ValueError):
        PlanSummary(create=-1, change=0, replace=0, destroy=0)
    with pytest.raises(ValueError):
        PlanSummary(create=True, change=0, replace=0, destroy=0)  # type: ignore[arg-type]


def test_reason_is_capped_and_no_plan_value_is_echoed_in_refusals() -> None:
    ledger = ApprovalLedger()
    ledger.add_plan(plan())
    long_reason = "x" * 500
    approval = ledger.record_decision("plan-1", APPROVER, "approved", POLICY, T0, reason=long_reason)
    assert len(approval.reason) == 200
    with pytest.raises(ApprovalRefused) as info:
        check_apply(approval, context(plan_sha256=OTHER_DIGEST), ledger)
    assert DIGEST not in info.value.reason and OTHER_DIGEST not in info.value.reason
