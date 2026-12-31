"""Stage G03 serialized simulated apply, callback verification, partial failure and audit (T-G03).

Simulated only: the dummy protected workflow from G01, the G02 approval binding and an ApplyStore. No network,
no Terraform, no PostgreSQL. The store is the memory adapter here, and the SQL adapter runs on SQLite (same code path).

Approvals are real G02 decisions recorded by a test-only approver, so the G02 rules are the ones under test.
Test-only identities only.

Clauses covered:
- one active run per state key; a second operation is queued and the active run is never cancelled.
- a verified callback starts the next queued operation after re-checking it.
- a duplicate, mismatched, unknown or malformed callback is refused and changes no operation state.
- a partial failure (outcome failed) holds the state and queued operations; nothing is retried or redispatched.
- a corrective plan with a new digest and a new approval is needed to release a held state.
- wrong target, wrong backend, stale commit, expired plan, replaced plan, missing approval, self approval, replayed
  approval and unknown secret reference are refused before dispatch with a fixed reason in the timeline.
- the timeline is project scoped and holds no secret value, plan digest or plan content.
- a restart recovers the hold; an in-flight run is interrupted and never re-dispatched (SQL adapter on SQLite).
- the feature flag `simulated_apply` is off by default.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.feature_flags import FEATURES, parse_feature_flags
from app.secrets.reference import reset_references, store_reference
from app.services.approval_db import GateEvidence
from app.services.approval_policy import PlanSummary
from app.services.callback_service import CallbackRejected
from app.services.dispatch_service import SimulatedDispatcher
from app.services.simulated_apply import (
    HELD_REASON,
    ApplyRefused,
    ApprovalEvidence,
    PlanRecord,
    SimulatedApplyService,
)
from app.services.simulated_apply_store import MemoryApplyStore
from app.stage_g.run_correlation import RunCallback, RunRegistry
from app.stage_g.source_binding import Expectation, SourceBinding
from app.stage_g.workflow_dispatch import DummyProtectedWorkflow

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
SHA = "0123456789abcdef0123456789abcdef01234567"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
REFERENCE = "projects/demo/workflow-ref"
AWS_KEY = "AKIAIOSFODNN7EXAMPLE"  # a synthetic canary, never a real credential
PROJECT = "project-a"
BACKEND = "backend-benign"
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
        backend=BACKEND,
        branch="release/app-1",
        workflow_ref="main",
    )


def _binding(**overrides: str) -> SourceBinding:
    values = {
        "tenant_id": "tenant-a",
        "account_id": "123456789012",
        "role_ref": "role/plan-benign",
        "backend": BACKEND,
        "branch": "release/app-1",
        "source_sha": SHA,
        "workflow_ref": "main",
    }
    values.update(overrides)
    return SourceBinding(**values)


APPROVER_ID = "test-approver"  # test-only identity, not an account
SECOND_APPROVER_ID = "test-approver-2"


class FixedApprovalSource:
    """Test-only approval input with the DbApprovalGate shape. It grants exactly what the test grants."""

    def __init__(self) -> None:
        self._grants: dict[tuple[str, str], ApprovalEvidence] = {}
        self._count = 0

    def grant(self, plan: PlanRecord, approver: str = APPROVER_ID) -> ApprovalEvidence:
        self._count += 1
        evidence = ApprovalEvidence(
            request_id=plan.request_id,
            plan_digest=plan.plan_digest,
            approver=approver,
            approval_id=str(uuid.UUID(int=self._count)),
        )
        self._grants[(plan.request_id, plan.plan_digest)] = evidence
        return evidence

    def approval_for(self, request_id: str, plan_digest: str) -> ApprovalEvidence | None:
        return self._grants.get((request_id, plan_digest))


def _plan(
    request_id: str = "req-1", digest: str = DIGEST_A, state_key: str = "state-a", **overrides: object
) -> PlanRecord:
    values: dict[str, object] = {
        "request_id": request_id,
        "state_key": state_key,
        "backend": BACKEND,
        "plan_digest": digest,
        "source_sha": SHA,
        "requested_by": "test-requester",
        "summary": PlanSummary(create=1, change=0, replace=0, destroy=0),
        "created_at": NOW - timedelta(minutes=1),
        "expires_at": NOW + timedelta(hours=1),
    }
    values.update(overrides)
    return PlanRecord(**values)  # type: ignore[arg-type]


def _service(
    store: object | None = None, now: datetime = NOW
) -> tuple[SimulatedApplyService, DummyProtectedWorkflow, FixedApprovalSource]:
    workflow = DummyProtectedWorkflow(default_ref="main")
    source = FixedApprovalSource()
    service = SimulatedApplyService(
        SimulatedDispatcher(workflow, RunRegistry()),
        source,
        store if store is not None else MemoryApplyStore(),  # type: ignore[arg-type]
        clock=lambda: now,
    )
    return service, workflow, source


def _submit(
    service: SimulatedApplyService,
    plan: PlanRecord,
    approval: object,
    expected: Expectation,
    *,
    corr: int,
    binding: SourceBinding | None = None,
    project: str = PROJECT,
    secret_reference: str = REFERENCE,
):  # type: ignore[no-untyped-def]
    """Submit. The approval comes from the approval source; the argument documents the grant the test made."""
    return service.submit(
        project_slug=project,
        plan=plan,
        binding=binding or _binding(),
        expectation=expected,
        correlation_id=_corr(corr),
        secret_reference=secret_reference,
    )


def _register_and_approve(service, source, plan: PlanRecord) -> ApprovalEvidence:  # type: ignore[no-untyped-def]
    service.register_plan(plan)
    return source.grant(plan)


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


def _two_ops(service, source, expected: Expectation):  # type: ignore[no-untyped-def]
    plan_a = _plan("req-1", DIGEST_A)
    plan_b = _plan("req-2", DIGEST_B)
    approval_a = _register_and_approve(service, source, plan_a)
    approval_b = _register_and_approve(service, source, plan_b)
    first = _submit(service, plan_a, approval_a, expected, corr=1)
    second = _submit(service, plan_b, approval_b, expected, corr=2)
    return first, second


def _run(service, op):  # type: ignore[no-untyped-def]
    return service._dispatcher.registry.get(op.run_id)  # noqa: SLF001 - simulation test reads the registry


# ---- serialization ------------------------------------------------------------------------------------------


def test_second_operation_is_queued_and_the_active_run_is_not_cancelled(expected: Expectation) -> None:
    service, workflow, source = _service()
    first, second = _two_ops(service, source, expected)
    assert first.status == "dispatched"
    assert second.status == "queued"
    assert len(workflow.requests) == 1, "only the active operation is dispatched"
    assert service.timeline(first.operation_id, project_slug=PROJECT)[0] == "dispatched"


def test_success_callback_starts_the_next_queued_operation(expected: Expectation) -> None:
    service, workflow, source = _service()
    first, second = _two_ops(service, source, expected)
    service.callback(first.run_id, _callback(_run(service, first)))
    assert first.status == "succeeded"
    assert second.status == "dispatched"
    assert len(workflow.requests) == 2
    _, events = service.timeline(second.operation_id, project_slug=PROJECT)
    assert [event.event for event in events] == ["submitted", "queued", "dispatched"]


def test_different_state_keys_are_not_serialized_together(expected: Expectation) -> None:
    service, workflow, source = _service()
    plan_a = _plan("req-1", DIGEST_A)
    plan_b = _plan("req-2", DIGEST_B, state_key="state-b")
    first = _submit(service, plan_a, _register_and_approve(service, source, plan_a), expected, corr=1)
    second = _submit(service, plan_b, _register_and_approve(service, source, plan_b), expected, corr=2)
    assert first.status == "dispatched"
    assert second.status == "dispatched"
    assert len(workflow.requests) == 2


# ---- callback verification ------------------------------------------------------------------------------------


def test_duplicate_callback_is_refused_and_changes_nothing(expected: Expectation) -> None:
    service, _, source = _service()
    first, _ = _two_ops(service, source, expected)
    run = _run(service, first)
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
    service, _, source = _service()
    first, _ = _two_ops(service, source, expected)
    run = _run(service, first)
    with pytest.raises(CallbackRejected) as refused:
        service.callback(run.run_id, _callback(run, **override))
    assert refused.value.reason == reason
    assert first.status == "dispatched"
    assert first.summary is None


def test_callback_for_an_unknown_run_is_refused(expected: Expectation) -> None:
    service, _, source = _service()
    _two_ops(service, source, expected)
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
    service, _, source = _service()
    first, _ = _two_ops(service, source, expected)
    run = _run(service, first)
    with pytest.raises(CallbackRejected) as refused:
        service.callback(run.run_id, _callback(run, summary=summary))
    assert refused.value.reason == "summary"
    assert first.status == "dispatched"


def test_secret_like_callback_value_is_refused_and_never_recorded(expected: Expectation) -> None:
    service, _, source = _service()
    first, _ = _two_ops(service, source, expected)
    run = _run(service, first)
    with pytest.raises(CallbackRejected) as refused:
        service.callback(run.run_id, _callback(run, ref=AWS_KEY))
    assert refused.value.reason == "secret-like value"
    assert AWS_KEY not in str(refused.value)
    assert first.status == "dispatched"
    assert AWS_KEY not in repr(service.timeline(first.operation_id, project_slug=PROJECT))


# ---- partial failure --------------------------------------------------------------------------------------------


def test_partial_failure_holds_the_state_and_queued_operations_without_retry(expected: Expectation) -> None:
    service, workflow, source = _service()
    first, second = _two_ops(service, source, expected)
    run = _run(service, first)
    service.callback(run.run_id, _callback(run, outcome="failed"))
    assert first.status == "failed_partial"
    assert second.status == "held"
    assert len(workflow.requests) == 1, "no blind retry and no redispatch after a partial failure"

    plan_c = _plan("req-3", DIGEST_C)
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, plan_c, None, expected, corr=3)
    assert refused.value.reason == HELD_REASON
    assert len(workflow.requests) == 1
    _, events = service.timeline(second.operation_id, project_slug=PROJECT)
    assert [event.reason for event in events if event.event == "held"] == [HELD_REASON]


def test_failed_digest_is_never_accepted_again(expected: Expectation) -> None:
    service, _, source = _service()
    first, _ = _two_ops(service, source, expected)
    run = _run(service, first)
    service.callback(run.run_id, _callback(run, outcome="failed"))
    with pytest.raises(ApplyRefused) as refused:
        service.release_hold("state-a", _plan("req-1", DIGEST_A))
    assert refused.value.reason == "plan_already_failed"


def test_release_needs_a_new_corrective_plan_and_a_new_approval(expected: Expectation) -> None:
    service, workflow, source = _service()
    first, _ = _two_ops(service, source, expected)
    run = _run(service, first)
    service.callback(run.run_id, _callback(run, outcome="failed"))

    corrective = _plan("req-3", DIGEST_C)
    service.register_plan(corrective)
    service.release_hold("state-a", corrective)
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, corrective, None, expected, corr=3)
    assert refused.value.reason == "not_approved"
    assert len(workflow.requests) == 1

    op = _submit(service, corrective, source.grant(corrective), expected, corr=4)
    assert op.status == "dispatched"
    assert len(workflow.requests) == 2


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
    service, workflow, source = _service()
    plan = _plan()
    approval = _register_and_approve(service, source, plan)
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, plan, approval, expected, corr=1, binding=_binding(**override))
    assert refused.value.reason == reason
    assert workflow.requests == []
    assert [e.event for e in service.timeline(_last_op_id(service), project_slug=PROJECT)[1]] == [
        "submitted",
        "refused",
    ]


def _last_op_id(service: SimulatedApplyService) -> str:
    return next(iter(service._ops))  # noqa: SLF001 - the only operation of the test


def test_wrong_backend_in_the_saved_plan_is_refused(expected: Expectation) -> None:
    service, workflow, source = _service()
    plan = _plan(backend="backend-other")
    approval = _register_and_approve(service, source, plan)
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, plan, approval, expected, corr=1)
    assert refused.value.reason == "wrong_backend"
    assert workflow.requests == []


def test_self_approval_is_refused_by_g03_even_when_g02_evidence_is_forged(expected: Expectation) -> None:
    service, workflow, source = _service()
    plan = _plan()
    _register_and_approve(service, source, plan)
    forged = source.grant(plan, approver="test-requester")
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, plan, forged, expected, corr=1)
    assert refused.value.reason == "self_approval"
    assert workflow.requests == []


def test_missing_approval_is_refused(expected: Expectation) -> None:
    service, workflow, source = _service()
    plan = _plan()
    service.register_plan(plan)
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, plan, None, expected, corr=1)
    assert refused.value.reason == "not_approved"
    assert workflow.requests == []


def test_replaced_plan_is_refused_as_superseded(expected: Expectation) -> None:
    service, workflow, source = _service()
    old = _plan(digest=DIGEST_A)
    old_approval = _register_and_approve(service, source, old)
    service.register_plan(_plan(digest=DIGEST_B))
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, old, old_approval, expected, corr=1)
    assert refused.value.reason == "plan_superseded"
    assert workflow.requests == []


def test_expired_plan_is_refused(expected: Expectation) -> None:
    service, workflow, source = _service(now=NOW)
    plan = _plan(expires_at=NOW + timedelta(minutes=5))
    approval = _register_and_approve(service, source, plan)
    late, late_workflow, _ = _service(now=NOW + timedelta(hours=2))
    late.register_plan(plan)
    with pytest.raises(ApplyRefused) as refused:
        _submit(late, plan, approval, expected, corr=1)
    assert refused.value.reason == "plan_expired"
    assert late_workflow.requests == []


def test_stale_commit_is_refused(expected: Expectation) -> None:
    service, workflow, source = _service()
    plan = _plan()
    approval = _register_and_approve(service, source, plan)
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, plan, approval, expected, corr=1, binding=_binding(source_sha=OTHER_SHA))
    assert refused.value.reason == "stale_commit"
    assert workflow.requests == []


def test_plan_that_was_never_registered_is_refused(expected: Expectation) -> None:
    service, workflow, source = _service()
    plan = _plan()
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, plan, None, expected, corr=1)
    assert refused.value.reason == "unknown_plan"
    assert workflow.requests == []


def test_replayed_approval_is_refused_after_its_single_use(expected: Expectation) -> None:
    service, workflow, source = _service()
    plan = _plan()
    approval = _register_and_approve(service, source, plan)
    first = _submit(service, plan, approval, expected, corr=1)
    run = _run(service, first)
    service.callback(run.run_id, _callback(run))
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, plan, approval, expected, corr=2)
    assert refused.value.reason == "replayed"
    assert len(workflow.requests) == 1


def test_unknown_secret_reference_is_refused_before_dispatch(expected: Expectation) -> None:
    service, workflow, source = _service()
    plan = _plan()
    approval = _register_and_approve(service, source, plan)
    with pytest.raises(ApplyRefused) as refused:
        # A reference name that is not registered. Not a password.
        _submit(service, plan, approval, expected, corr=1, secret_reference="projects/demo/missing")  # noqa: S106
    assert refused.value.reason == "secret reference unknown"
    assert workflow.requests == []


# ---- timeline, scope and redaction ----------------------------------------------------------------------------


def test_timeline_is_scoped_to_its_project(expected: Expectation) -> None:
    service, _, source = _service()
    plan = _plan()
    _submit(service, plan, _register_and_approve(service, source, plan), expected, corr=1)
    with pytest.raises(ApplyRefused) as refused:
        service.timeline(_last_op_id(service), project_slug="project-b")
    assert refused.value.reason == "unknown operation"


def test_secret_like_reference_is_refused_and_absent_from_timeline(expected: Expectation) -> None:
    service, workflow, source = _service()
    plan_a = _plan("req-1", DIGEST_A)
    op = _submit(service, plan_a, _register_and_approve(service, source, plan_a), expected, corr=1)
    plan_b = _plan("req-9", DIGEST_B, state_key="state-b")
    with pytest.raises(ApplyRefused) as refused:
        _submit(
            service, plan_b, _register_and_approve(service, source, plan_b), expected, corr=2, secret_reference=AWS_KEY
        )
    assert refused.value.reason == "secret reference name"
    assert len(workflow.requests) == 1
    dump = repr(service.timeline(op.operation_id, project_slug=PROJECT))
    assert AWS_KEY not in dump
    assert DIGEST_A not in dump


def test_simulated_apply_flag_is_off_by_default() -> None:
    assert FEATURES["simulated_apply"].accepted is False
    assert parse_feature_flags("", non_production=False) == frozenset()


class _DbGateLike:
    """Shaped like approval_db.DbApprovalGate: returns the G02 GateEvidence, approval id included."""

    def approval_for(self, request_id: str, plan_digest: str) -> GateEvidence:
        return GateEvidence(
            request_id=request_id,
            plan_digest=plan_digest,
            approver=APPROVER_ID,
            approval_id=str(uuid.UUID(int=99)),
        )


def test_db_gate_evidence_is_accepted_and_its_approval_id_is_the_single_use_key(expected: Expectation) -> None:
    workflow = DummyProtectedWorkflow(default_ref="main")
    service = SimulatedApplyService(
        SimulatedDispatcher(workflow, RunRegistry()), _DbGateLike(), MemoryApplyStore(), clock=lambda: NOW
    )
    plan = _plan()
    service.register_plan(plan)
    first = _submit(service, plan, None, expected, corr=1)
    assert first.status == "dispatched"
    assert first.approval is not None and first.approval.approval_id == str(uuid.UUID(int=99))
    with pytest.raises(ApplyRefused) as refused:
        _submit(service, plan, None, expected, corr=2)
    assert refused.value.reason == "replayed"
    assert len(workflow.requests) == 1
