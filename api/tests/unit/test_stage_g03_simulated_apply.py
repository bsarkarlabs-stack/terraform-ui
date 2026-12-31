"""Stage G03 serialized simulated apply, callback verification, partial failure and audit (T-G03).

Simulated only: the dummy protected workflow from G01 and the in-memory run registry. No network, no Terraform.
Approval comes from a test-only gate; the real G02 approval path is not in this tree yet, so the default gate
grants nothing and every apply is refused.

Clauses covered:
- one active run per state key; a second operation is queued and the active run is never cancelled.
- a verified callback starts the next queued operation after re-checking it.
- a duplicate, mismatched, unknown or malformed callback is refused and changes no operation state.
- a partial failure (outcome failed) holds the state and queued operations; nothing is retried or redispatched.
- a corrective plan with a new digest and a new approval is needed to release a held state.
- wrong target, self-approval, replaced plan, expired plan, stale commit, missing approval and unknown secret
  reference are each refused before dispatch, with a fixed reason recorded in the timeline.
- the timeline is project scoped and holds no secret value, plan digest or plan content.
- the feature flag `simulated_apply` is off by default.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import pytest

from app.feature_flags import FEATURES, parse_feature_flags
from app.secrets.reference import reset_references, store_reference
from app.services.callback_service import CallbackRejected
from app.services.dispatch_service import SimulatedDispatcher
from app.services.simulated_apply import (
    HELD_REASON,
    ApplyRefused,
    ApprovalEvidence,
    PlanRecord,
    SimulatedApplyService,
)
from app.stage_g.run_correlation import RunCallback, RunRegistry
from app.stage_g.source_binding import Expectation, SourceBinding
from app.stage_g.workflow_dispatch import DummyProtectedWorkflow

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
SHA = "0123456789abcdef0123456789abcdef01234567"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
REFERENCE = "projects/demo/workflow-ref"
AWS_KEY = "AKIAIOSFODNN7EXAMPLE"  # a synthetic canary, never a real credential
PROJECT = "project-a"
SUMMARY_OK = {"create": 1, "change": 0, "replace": 0, "destroy": 0}


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def _corr(n: int) -> str:
    return f"{n:032x}"


DIGEST_A = _digest("plan-a")
DIGEST_B = _digest("plan-b")
DIGEST_C = _digest("plan-c")


@pytest.fixture(autouse=True)
def _clean_references() -> None:
    reset_references()
    store_reference(REFERENCE, fingerprint="sha256:" + "a" * 64)
    yield
    reset_references()


@pytest.fixture
def expected() -> Expectation:
    return Expectation(
        tenant_id="tenant-a",
        account_id="123456789012",
        role_ref="role/plan-benign",
        backend="backend-benign",
        branch="release/app-1",
        workflow_ref="main",
    )


def _binding(**overrides: str) -> SourceBinding:
    values = {
        "tenant_id": "tenant-a",
        "account_id": "123456789012",
        "role_ref": "role/plan-benign",
        "backend": "backend-benign",
        "branch": "release/app-1",
        "source_sha": SHA,
        "workflow_ref": "main",
    }
    values.update(overrides)
    return SourceBinding(**values)


def _plan(request_id: str = "req-1", digest: str = DIGEST_A, **overrides: object) -> PlanRecord:
    values: dict[str, object] = {
        "request_id": request_id,
        "state_key": "state-a",
        "plan_digest": digest,
        "source_sha": SHA,
        "requested_by": "requester-1",
        "expires_at": NOW + timedelta(hours=1),
    }
    values.update(overrides)
    return PlanRecord(**values)  # type: ignore[arg-type]


class FixedGate:
    """Test-only approval gate. It grants exactly the approvals it is given."""

    def __init__(self, *grants: ApprovalEvidence) -> None:
        self._grants = {(grant.request_id, grant.plan_digest): grant for grant in grants}

    def approval_for(self, request_id: str, plan_digest: str) -> ApprovalEvidence | None:
        return self._grants.get((request_id, plan_digest))


def _approve(request_id: str = "req-1", digest: str = DIGEST_A, approver: str = "approver-2") -> ApprovalEvidence:
    return ApprovalEvidence(request_id=request_id, plan_digest=digest, approver=approver)


def _service(*grants: ApprovalEvidence, now: datetime = NOW) -> tuple[SimulatedApplyService, DummyProtectedWorkflow]:
    workflow = DummyProtectedWorkflow(default_ref="main")
    dispatcher = SimulatedDispatcher(workflow, RunRegistry())
    gate = FixedGate(*grants) if grants else None
    service = SimulatedApplyService(dispatcher, approval_gate=gate, clock=lambda: now)
    return service, workflow


def _submit(
    service: SimulatedApplyService,
    plan: PlanRecord,
    expected: Expectation,
    *,
    corr: int,
    binding: SourceBinding | None = None,
    project: str = PROJECT,
    secret_reference: str = REFERENCE,
):  # type: ignore[no-untyped-def]
    service.register_plan(plan)
    return service.submit(
        project_slug=project,
        plan=plan,
        binding=binding or _binding(),
        expectation=expected,
        correlation_id=_corr(corr),
        secret_reference=secret_reference,
    )


def _callback(run, outcome: str = "succeeded", summary: dict | None = None, **overrides: str) -> RunCallback:  # type: ignore[no-untyped-def]
    values: dict[str, object] = {
        "run_id": run.run_id,
        "correlation_id": run.correlation_id,
        "source_sha": run.source_sha,
        "ref": run.ref,
        "outcome": outcome,
        "summary": dict(summary if summary is not None else SUMMARY_OK),
    }
    values.update(overrides)
    return RunCallback(**values)  # type: ignore[arg-type]


def _two_ops(service: SimulatedApplyService, expected: Expectation):  # type: ignore[no-untyped-def]
    first = _submit(service, _plan("req-1", DIGEST_A), expected, corr=1)
    second = _submit(service, _plan("req-2", DIGEST_B), expected, corr=2)
    return first, second


def _grants_for_two() -> tuple[ApprovalEvidence, ApprovalEvidence]:
    return _approve("req-1", DIGEST_A), _approve("req-2", DIGEST_B)


# ---- serialization ------------------------------------------------------------------------------------------


def test_second_operation_is_queued_and_the_active_run_is_not_cancelled(expected: Expectation) -> None:
    service, workflow = _service(*_grants_for_two())
    first, second = _two_ops(service, expected)
    assert first.status == "dispatched"
    assert second.status == "queued"
    assert len(workflow.requests) == 1, "only the active operation is dispatched"
    assert service.timeline(first.operation_id, project_slug=PROJECT)[0] == "dispatched"


def test_success_callback_starts_the_next_queued_operation(expected: Expectation) -> None:
    service, workflow = _service(*_grants_for_two())
    first, second = _two_ops(service, expected)
    run = service._dispatcher.registry.get(first.run_id)  # noqa: SLF001 - simulation test reads the registry
    service.callback(run.run_id, _callback(run))
    assert first.status == "succeeded"
    assert second.status == "dispatched"
    assert len(workflow.requests) == 2
    _, events = service.timeline(second.operation_id, project_slug=PROJECT)
    assert [event.event for event in events] == ["submitted", "queued", "dispatched"]


def test_different_state_keys_are_not_serialized_together(expected: Expectation) -> None:
    service, workflow = _service(_approve("req-1", DIGEST_A), _approve("req-2", DIGEST_B))
    first = _submit(service, _plan("req-1", DIGEST_A), expected, corr=1)
    other = _plan("req-2", DIGEST_B, state_key="state-b")
    second = _submit(service, other, expected, corr=2)
    assert first.status == "dispatched"
    assert second.status == "dispatched"
    assert len(workflow.requests) == 2


# ---- callback verification ------------------------------------------------------------------------------------


def test_duplicate_callback_is_refused_and_changes_nothing(expected: Expectation) -> None:
    service, _ = _service(*_grants_for_two())
    first, _ = _two_ops(service, expected)
    run = service._dispatcher.registry.get(first.run_id)  # noqa: SLF001
    service.callback(run.run_id, _callback(run, summary={"create": 2, "change": 0, "replace": 0, "destroy": 0}))
    with pytest.raises(CallbackRejected) as refused:
        service.callback(run.run_id, _callback(run))
    assert refused.value.reason == "duplicate callback"
    assert first.status == "succeeded"
    assert first.summary == {"create": 2, "change": 0, "replace": 0, "destroy": 0}


@pytest.mark.parametrize(
    ("override", "reason"),
    [
        ({"correlation_id": _corr(99)}, "correlation id"),
        ({"source_sha": OTHER_SHA}, "source sha"),
        ({"ref": "release/other"}, "workflow ref"),
    ],
)
def test_mismatched_callback_is_refused_and_the_run_stays_dispatched(
    expected: Expectation, override: dict[str, str], reason: str
) -> None:
    service, _ = _service(*_grants_for_two())
    first, _ = _two_ops(service, expected)
    run = service._dispatcher.registry.get(first.run_id)  # noqa: SLF001
    with pytest.raises(CallbackRejected) as refused:
        service.callback(run.run_id, _callback(run, **override))
    assert refused.value.reason == reason
    assert first.status == "dispatched"
    assert first.summary is None


def test_callback_for_an_unknown_run_is_refused(expected: Expectation) -> None:
    service, _ = _service(*_grants_for_two())
    _two_ops(service, expected)
    with pytest.raises(CallbackRejected) as refused:
        service.callback(424242, RunCallback(424242, _corr(1), SHA, "main", "succeeded", SUMMARY_OK))
    assert refused.value.reason == "unknown run"


@pytest.mark.parametrize(
    "summary",
    [
        {"create": 1, "change": 0, "replace": 0},
        {"create": True, "change": 0, "replace": 0, "destroy": 0},
        {"create": -1, "change": 0, "replace": 0, "destroy": 0},
        {"create": 1, "change": 0, "replace": 0, "destroy": 0, "note": 1},
    ],
)
def test_callback_summary_must_be_the_fixed_non_negative_counts(expected: Expectation, summary: dict) -> None:
    service, _ = _service(*_grants_for_two())
    first, _ = _two_ops(service, expected)
    run = service._dispatcher.registry.get(first.run_id)  # noqa: SLF001
    with pytest.raises(CallbackRejected) as refused:
        service.callback(run.run_id, _callback(run, summary=summary))
    assert refused.value.reason == "summary"
    assert first.status == "dispatched"


def test_secret_like_callback_value_is_refused_and_never_recorded(expected: Expectation) -> None:
    service, _ = _service(*_grants_for_two())
    first, _ = _two_ops(service, expected)
    run = service._dispatcher.registry.get(first.run_id)  # noqa: SLF001
    with pytest.raises(CallbackRejected) as refused:
        service.callback(run.run_id, _callback(run, ref=AWS_KEY))
    assert refused.value.reason == "secret-like value"
    assert AWS_KEY not in str(refused.value)
    assert first.status == "dispatched"
    assert AWS_KEY not in repr(service.audit_events())


# ---- partial failure --------------------------------------------------------------------------------------------


def test_partial_failure_holds_the_state_and_queued_operations_without_retry(expected: Expectation) -> None:
    service, workflow = _service(*_grants_for_two())
    first, second = _two_ops(service, expected)
    run = service._dispatcher.registry.get(first.run_id)  # noqa: SLF001
    failed_summary = {"create": 1, "change": 0, "replace": 0, "destroy": 0}
    service.callback(run.run_id, _callback(run, outcome="failed", summary=failed_summary))
    assert first.status == "failed_partial"
    assert second.status == "held"
    assert len(workflow.requests) == 1, "no blind retry and no redispatch after a partial failure"

    third = _plan("req-3", DIGEST_C)
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, third, expected, corr=3)
    assert refused.value.reason == HELD_REASON
    assert len(workflow.requests) == 1
    reasons = [event.reason for event in service.audit_events() if event.event == "held"]
    assert reasons == [HELD_REASON]


def test_failed_digest_is_never_accepted_again(expected: Expectation) -> None:
    service, _ = _service(*_grants_for_two())
    first, _ = _two_ops(service, expected)
    run = service._dispatcher.registry.get(first.run_id)  # noqa: SLF001
    service.callback(run.run_id, _callback(run, outcome="failed"))
    with pytest.raises(ApplyRefused) as refused:
        service.release_hold("state-a", _plan("req-1", DIGEST_A))
    assert refused.value.reason == "plan already failed"


def test_release_needs_a_new_corrective_plan_and_a_new_approval(expected: Expectation) -> None:
    corrective_grant = _approve("req-3", DIGEST_C)
    service, workflow = _service(*_grants_for_two(), corrective_grant)
    first, _ = _two_ops(service, expected)
    run = service._dispatcher.registry.get(first.run_id)  # noqa: SLF001
    service.callback(run.run_id, _callback(run, outcome="failed"))

    corrective = _plan("req-3", DIGEST_C)
    service.register_plan(corrective)
    service.release_hold("state-a", corrective)
    op = _submit(service, corrective, expected, corr=3)
    assert op.status == "dispatched"
    assert len(workflow.requests) == 2

    no_grant_service, _ = _service()
    no_grant_service.register_plan(corrective)
    with pytest.raises(ApplyRefused) as refused:
        no_grant_service.submit(
            project_slug=PROJECT,
            plan=corrective,
            binding=_binding(),
            expectation=expected,
            correlation_id=_corr(3),
            secret_reference=REFERENCE,
        )
    assert refused.value.reason == "approval missing"


# ---- negative cases before dispatch ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("override", "reason"),
    [
        ({"branch": "release/other"}, "branch"),
        ({"tenant_id": "tenant-b"}, "tenant"),
        ({"account_id": "210987654321"}, "account"),
        ({"role_ref": "role/apply-other"}, "role"),
        ({"backend": "backend-other"}, "backend"),
        ({"workflow_ref": "release/app-1"}, "workflow_ref"),
    ],
)
def test_wrong_target_is_refused_before_queue_and_dispatch(
    expected: Expectation, override: dict[str, str], reason: str
) -> None:
    service, workflow = _service(_approve())
    plan = _plan()
    service.register_plan(plan)
    with pytest.raises(ApplyRefused) as refused:
        service.submit(
            project_slug=PROJECT,
            plan=plan,
            binding=_binding(**override),
            expectation=expected,
            correlation_id=_corr(1),
            secret_reference=REFERENCE,
        )
    assert refused.value.reason == reason
    assert workflow.requests == []
    assert [e.event for e in service.audit_events()] == ["submitted", "refused"]


def test_self_approval_is_refused(expected: Expectation) -> None:
    service, workflow = _service(_approve(approver="requester-1"))
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, _plan(), expected, corr=1)
    assert refused.value.reason == "self approval"
    assert workflow.requests == []


def test_missing_approval_is_refused_by_the_default_gate(expected: Expectation) -> None:
    service = SimulatedApplyService(
        SimulatedDispatcher(DummyProtectedWorkflow(default_ref="main"), RunRegistry()),
        clock=lambda: NOW,
    )
    plan = _plan()
    service.register_plan(plan)
    with pytest.raises(ApplyRefused) as refused:
        service.submit(
            project_slug=PROJECT,
            plan=plan,
            binding=_binding(),
            expectation=expected,
            correlation_id=_corr(1),
            secret_reference=REFERENCE,
        )
    assert refused.value.reason == "approval missing"


def test_approval_for_another_plan_digest_is_refused(expected: Expectation) -> None:
    service, workflow = _service(_approve(digest=DIGEST_B))
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, _plan(), expected, corr=1)
    assert refused.value.reason == "approval missing"
    assert workflow.requests == []


def test_replaced_plan_is_refused_and_the_old_digest_does_not_dispatch(expected: Expectation) -> None:
    service, workflow = _service(_approve(digest=DIGEST_A), _approve(digest=DIGEST_B))
    old = _plan(digest=DIGEST_A)
    service.register_plan(old)
    service.register_plan(_plan(digest=DIGEST_B))
    with pytest.raises(ApplyRefused) as refused:
        service.submit(
            project_slug=PROJECT,
            plan=old,
            binding=_binding(),
            expectation=expected,
            correlation_id=_corr(1),
            secret_reference=REFERENCE,
        )
    assert refused.value.reason == "plan replaced"
    assert workflow.requests == []


def test_expired_plan_is_refused(expected: Expectation) -> None:
    service, workflow = _service(_approve(), now=NOW + timedelta(hours=2))
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, _plan(), expected, corr=1)
    assert refused.value.reason == "plan expired"
    assert workflow.requests == []


def test_stale_commit_is_refused(expected: Expectation) -> None:
    service, workflow = _service(_approve())
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, _plan(source_sha=OTHER_SHA), expected, corr=1)
    assert refused.value.reason == "stale commit"
    assert workflow.requests == []


def test_plan_that_was_never_registered_is_refused(expected: Expectation) -> None:
    service, workflow = _service(_approve())
    with pytest.raises(ApplyRefused) as refused:
        service.submit(
            project_slug=PROJECT,
            plan=_plan(),
            binding=_binding(),
            expectation=expected,
            correlation_id=_corr(1),
            secret_reference=REFERENCE,
        )
    assert refused.value.reason == "plan unknown"
    assert workflow.requests == []


def test_unknown_secret_reference_is_refused_before_dispatch(expected: Expectation) -> None:
    service, workflow = _service(_approve())
    with pytest.raises(ApplyRefused) as refused:
        # A reference name that is not registered. Not a password.
        _submit(service, _plan(), expected, corr=1, secret_reference="projects/demo/missing")  # noqa: S106
    assert refused.value.reason == "secret reference unknown"
    assert workflow.requests == []


# ---- timeline, scope and redaction ----------------------------------------------------------------------------


def test_timeline_is_scoped_to_its_project(expected: Expectation) -> None:
    service, _ = _service(_approve())
    op = _submit(service, _plan(), expected, corr=1)
    with pytest.raises(ApplyRefused) as refused:
        service.timeline(op.operation_id, project_slug="project-b")
    assert refused.value.reason == "unknown operation"


def test_secret_like_reference_is_refused_and_absent_from_timeline_and_audit(expected: Expectation) -> None:
    service, workflow = _service(_approve(), _approve("req-9", DIGEST_B))
    op = _submit(service, _plan(), expected, corr=1)
    other = _plan("req-9", DIGEST_B, state_key="state-b")
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, other, expected, corr=2, secret_reference=AWS_KEY)
    assert refused.value.reason == "secret reference name"
    assert len(workflow.requests) == 1
    dump = repr(service.audit_events()) + repr(service.timeline(op.operation_id, project_slug=PROJECT))
    assert AWS_KEY not in dump
    assert DIGEST_A not in dump
    assert DIGEST_B not in dump


def test_simulated_apply_flag_is_off_by_default() -> None:
    assert FEATURES["simulated_apply"].accepted is False
    assert parse_feature_flags("", non_production=False) == frozenset()
