"""Serialized simulated apply (G03, master §8 and §17.13). Simulated only: no Terraform, no cloud, no network.

Approval is the G02 binding (app.services.approval_policy). The apply passes an approval object that G02 recorded
for this exact saved plan. G02 decides whether it is valid (request, target, backend, commit, plan digest, expiry,
supersession, replay). G03 adds the run rules on top:

1. A state held after an earlier partial failure accepts no operation. A corrective plan and a new approval are needed.
2. The source binding matches the project expectation (G01 check, before any dispatch).
3. The saved plan is known and the approval is checked by G02 (apply_refusal before queueing, check_apply at dispatch,
   which consumes the approval once). A plan digest that already failed is never accepted again.
4. Dispatch goes through the G01 dispatcher and run registry.

One active operation runs per state key. A second operation is queued and the active run is never cancelled.
A verified callback with outcome `succeeded` starts the next queued operation after re-checking it. A verified
callback with outcome `failed` is a partial failure: the state is held, queued operations are held, nothing is
retried and nothing is redispatched.

Persistence: every operation change and timeline event is written through an ApplyStore (PostgreSQL in the platform,
memory in unit tests). On start, the service recovers from the store: an operation that was dispatched when the
process stopped becomes `interrupted` and holds its state (an uncertain apply needs investigation), a queued
operation becomes `refused` (service_restarted), and a partial failure keeps its hold. Nothing is re-dispatched.

Events hold ids, fixed reasons, statuses and integer counts only. Never a plan, a state value, a secret or free text.
"""

from __future__ import annotations

import re
import threading
import uuid
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Protocol

from app.services.approval_policy import PlanSummary
from app.services.callback_service import CallbackRejected, verify_callback
from app.services.dispatch_service import SimulatedDispatcher
from app.stage_g.run_correlation import RunCallback
from app.stage_g.source_binding import Expectation, SourceBinding, SourceBindingError, check_binding
from app.stage_g.workflow_dispatch import DispatchRefusedError, SecretInPayloadError

DIGEST = re.compile(r"^[0-9a-f]{64}$")
STATE_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
PROJECT_SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
BACKEND = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")

HELD_REASON = "state_held"
INTERRUPTED_REASON = "service_restarted"
PLAN_FAILED_REASON = "plan_already_failed"


@dataclass(frozen=True)
class ApprovalEvidence:
    """What the approval source hands to simulated apply. `approval_id` is the single-use key (simulated_runs)."""

    request_id: str
    plan_digest: str
    approver: str
    approval_id: str | None = None


class ApprovalSource(Protocol):
    """Read-only approval input. approval_db.DbApprovalGate fits this protocol. It never records a use."""

    def approval_for(self, request_id: str, plan_digest: str) -> ApprovalEvidence | None: ...


class ApplyRefused(Exception):
    """An operation was refused before or at dispatch. `reason` is a fixed string."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"apply refused: {reason}")
        self.reason = reason


@dataclass(frozen=True)
class PlanRecord:
    """Metadata of a saved plan: digest, commit, backend, counts and times. No plan content."""

    request_id: str
    state_key: str
    backend: str
    plan_digest: str
    source_sha: str
    requested_by: str
    summary: PlanSummary
    created_at: datetime
    expires_at: datetime


@dataclass
class Operation:
    operation_id: str
    project_slug: str
    request_id: str
    state_key: str
    plan: PlanRecord
    binding: SourceBinding
    expectation: Expectation
    correlation_id: str
    secret_reference: str
    reference_project: str
    approval: ApprovalEvidence | None = None
    status: str = "submitted"
    run_id: int | None = None
    summary: Mapping[str, int] | None = None


@dataclass(frozen=True)
class TimelineEvent:
    seq: int
    operation_id: str | None
    event: str
    status: str
    reason: str | None
    run_id: int | None
    summary: Mapping[str, int] | None


class ApplyStore(Protocol):
    """Write-through persistence for operations and events. The platform uses PostgreSQL (simulated_apply_store.py)."""

    def save_operation(self, op: Operation) -> None: ...

    def append_event(self, event: TimelineEvent, *, state_key: str | None) -> int: ...

    def approval_used(self, approval_id: str) -> bool: ...

    def timeline(self, project_slug: str, operation_id: str) -> tuple[str, tuple[TimelineEvent, ...]] | None: ...

    def set_status(self, operation_id: str, status: str) -> None: ...

    def recover(self) -> list[Recovered]: ...


@dataclass(frozen=True)
class Recovered:
    """One recovery record in seq order: an operation that may still need a decision, or a released hold."""

    kind: str  # "operation" or "release"
    operation_id: str | None
    state_key: str
    status: str


class SimulatedApplyService:
    """Serialized simulated apply on top of an approval source (G02), the G01 dispatcher and an ApplyStore."""

    def __init__(
        self,
        dispatcher: SimulatedDispatcher,
        approvals: ApprovalSource,
        store: ApplyStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._dispatcher = dispatcher
        self._approvals = approvals
        self._store = store
        self._clock = clock if clock is not None else (lambda: datetime.now(UTC))
        self._lock = threading.Lock()
        self._ops: dict[str, Operation] = {}
        self._active: dict[str, str] = {}
        self._queue: dict[str, deque[str]] = {}
        self._held: dict[str, str] = {}
        self._registered: set[str] = set()
        self._latest: dict[str, str] = {}  # request_id -> newest registered plan digest
        self._failed_digests: set[str] = set()
        self._by_run: dict[int, str] = {}
        self._recover()

    # ---- plans -------------------------------------------------------------------------------------------

    def register_plan(self, plan: PlanRecord) -> None:
        """Record a saved plan. A newer plan of the same request supersedes the older one (refused as superseded)."""
        _check_plan_shape(plan)
        with self._lock:
            self._registered.add(plan.plan_digest)
            self._latest[plan.request_id] = plan.plan_digest

    # ---- operations --------------------------------------------------------------------------------------

    def submit(
        self,
        *,
        project_slug: str,
        plan: PlanRecord,
        binding: SourceBinding,
        expectation: Expectation,
        correlation_id: str,
        secret_reference: str,
        reference_project: str = "",
    ) -> Operation:
        if not PROJECT_SLUG.fullmatch(project_slug):
            raise ApplyRefused("project")
        _check_plan_shape(plan)
        with self._lock:
            op = Operation(
                operation_id=uuid.uuid4().hex,
                project_slug=project_slug,
                request_id=plan.request_id,
                state_key=plan.state_key,
                plan=plan,
                binding=binding,
                expectation=expectation,
                correlation_id=correlation_id,
                secret_reference=secret_reference,
                reference_project=reference_project,
            )
            self._ops[op.operation_id] = op
            self._event(op, "submitted")
            try:
                self._refuse_if_held(plan.state_key)
                self._check_binding(binding, expectation)
                self._check_plan(plan, binding, self._clock())
                op.approval = self._check_approval(plan, binding)
            except ApplyRefused as refusal:
                self._refuse(op, refusal.reason)
                raise
            if plan.state_key in self._active:
                op.status = "queued"
                self._queue.setdefault(plan.state_key, deque()).append(op.operation_id)
                self._event(op, "queued")
                return op
            self._start(op)
            return op

    def callback(self, run_id: int, callback: RunCallback) -> Operation:
        """Verify a callback and move the operation. A refused callback changes no operation state."""
        with self._lock:
            op_id = self._by_run.get(run_id)
            if op_id is None:
                self._event(None, "callback_refused", reason="unknown_run", state_key=None)
                raise CallbackRejected("unknown run")
            op = self._ops[op_id]
            try:
                record = verify_callback(self._dispatcher.registry, callback)
            except CallbackRejected as rejected:
                self._event(op, "callback_refused", reason=rejected.reason)
                raise
            op.summary = MappingProxyType(dict(record.summary or {}))
            self._active.pop(op.state_key, None)
            if record.outcome == "succeeded":
                op.status = "succeeded"
                self._event(op, "callback_accepted", summary=op.summary)
                self._event(op, "completed", summary=op.summary)
                self._start_next(op.state_key)
            else:
                op.status = "failed_partial"
                self._event(op, "partial_failure", summary=op.summary)
                self._failed_digests.add(op.plan.plan_digest)
                self._hold(op.state_key, op.operation_id)
            return op

    def release_hold(self, state_key: str, corrective: PlanRecord) -> None:
        """Release a held state with a corrective plan. The plan must be new, latest and unexpired. Approval follows."""
        _check_plan_shape(corrective)
        with self._lock:
            if state_key not in self._held:
                raise ApplyRefused("state_not_held")
            if corrective.state_key != state_key:
                raise ApplyRefused("state_key")
            if corrective.plan_digest in self._failed_digests:
                raise ApplyRefused(PLAN_FAILED_REASON)
            if self._latest.get(corrective.request_id) != corrective.plan_digest:
                raise ApplyRefused("plan_superseded")
            if corrective.expires_at <= self._clock():
                raise ApplyRefused("plan_expired")
            del self._held[state_key]
            self._event(None, "hold_released", state_key=state_key, status="released")

    # ---- read model --------------------------------------------------------------------------------------

    def timeline(self, operation_id: str, *, project_slug: str) -> tuple[str, tuple[TimelineEvent, ...]]:
        """Status and ordered events of one operation, read from the store and scoped to its project."""
        found = self._store.timeline(project_slug, operation_id)
        if found is None:
            raise ApplyRefused("unknown operation")
        return found

    # ---- internals (caller holds the lock) ---------------------------------------------------------------

    def _event(
        self,
        op: Operation | None,
        event: str,
        *,
        reason: str | None = None,
        summary: Mapping[str, int] | None = None,
        state_key: str | None = None,
        status: str | None = None,
    ) -> None:
        if op is not None:
            self._store.save_operation(op)
        timeline_event = TimelineEvent(
            seq=0,
            operation_id=op.operation_id if op is not None else None,
            event=event,
            status=status if status is not None else (op.status if op is not None else "unknown"),
            reason=reason,
            run_id=op.run_id if op is not None else None,
            summary=summary,
        )
        self._store.append_event(timeline_event, state_key=state_key if op is None else op.state_key)

    def _refuse(self, op: Operation, reason: str) -> None:
        op.status = "refused"
        self._event(op, "refused", reason=reason)

    def _refuse_if_held(self, state_key: str) -> None:
        if state_key in self._held:
            raise ApplyRefused(HELD_REASON)

    def _check_binding(self, binding: SourceBinding, expectation: Expectation) -> None:
        try:
            check_binding(binding, expectation)
        except SourceBindingError as error:
            raise ApplyRefused(error.reason) from error

    def _check_plan(self, plan: PlanRecord, binding: SourceBinding, now: datetime) -> None:
        if plan.plan_digest in self._failed_digests:
            raise ApplyRefused(PLAN_FAILED_REASON)
        if plan.plan_digest not in self._registered:
            raise ApplyRefused("unknown_plan")
        if self._latest.get(plan.request_id) != plan.plan_digest:
            raise ApplyRefused("plan_superseded")
        if plan.backend != binding.backend:
            raise ApplyRefused("wrong_backend")
        if plan.source_sha != binding.source_sha:
            raise ApplyRefused("stale_commit")
        if plan.expires_at <= now:
            raise ApplyRefused("plan_expired")

    def _check_approval(self, plan: PlanRecord, binding: SourceBinding) -> ApprovalEvidence:
        """Approval input from G02 for this exact plan. Fail closed on every missing or unusable field."""
        evidence = self._approvals.approval_for(plan.request_id, plan.plan_digest)
        if evidence is None:
            raise ApplyRefused("not_approved")
        if evidence.request_id != plan.request_id or evidence.plan_digest != plan.plan_digest:
            raise ApplyRefused("replaced_artifact")
        if evidence.approver == plan.requested_by:
            raise ApplyRefused("self_approval")
        if evidence.approval_id is None:
            raise ApplyRefused("approval_id_missing")
        if self._store.approval_used(evidence.approval_id):
            raise ApplyRefused("replayed")
        return evidence

    def _start(self, op: Operation) -> None:
        """Re-check the approval at dispatch (it may have been used or the plan replaced while queued)."""
        try:
            self._check_binding(op.binding, op.expectation)
            self._check_plan(op.plan, op.binding, self._clock())
            op.approval = self._check_approval(op.plan, op.binding)
        except ApplyRefused as error:
            self._refuse(op, error.reason)
            raise
        try:
            record = self._dispatcher.dispatch(
                op.binding,
                op.expectation,
                request_id=op.request_id,
                correlation_id=op.correlation_id,
                secret_reference=op.secret_reference,
                reference_project=op.reference_project,
            )
        except DispatchRefusedError as error:
            self._refuse(op, error.reason)
            raise ApplyRefused(error.reason) from error
        except SecretInPayloadError as error:
            self._refuse(op, "secret_like_value")
            raise ApplyRefused("secret_like_value") from error
        op.status = "dispatched"
        op.run_id = record.run_id
        self._active[op.state_key] = op.operation_id
        self._by_run[record.run_id] = op.operation_id
        self._event(op, "dispatched")

    def _start_next(self, state_key: str) -> None:
        queue = self._queue.get(state_key)
        while queue:
            op = self._ops[queue.popleft()]
            try:
                self._start(op)
            except ApplyRefused:
                continue
            return

    def _hold(self, state_key: str, failed_operation_id: str) -> None:
        self._held[state_key] = failed_operation_id
        queue = self._queue.pop(state_key, deque())
        while queue:
            op = self._ops[queue.popleft()]
            op.status = "held"
            self._event(op, "held", reason=HELD_REASON)

    def _recover(self) -> None:
        """Rebuild the hold state from the store. A run that was in flight is interrupted, never re-dispatched."""
        for item in self._store.recover():
            if item.kind == "release":
                self._held.pop(item.state_key, None)
                continue
            if item.operation_id is None:
                continue
            if item.status == "dispatched":
                self._store.set_status(item.operation_id, "interrupted")
                self._store.append_event(
                    TimelineEvent(0, item.operation_id, "interrupted", "interrupted", INTERRUPTED_REASON, None, None),
                    state_key=item.state_key,
                )
                self._held[item.state_key] = item.operation_id
            elif item.status == "queued":
                self._store.set_status(item.operation_id, "refused")
                self._store.append_event(
                    TimelineEvent(0, item.operation_id, "refused", "refused", INTERRUPTED_REASON, None, None),
                    state_key=item.state_key,
                )
            elif item.status == "failed_partial":
                self._held[item.state_key] = item.operation_id


def _check_plan_shape(plan: PlanRecord) -> None:
    if not REQUEST_ID.fullmatch(plan.request_id):
        raise ApplyRefused("request_id")
    if not STATE_KEY.fullmatch(plan.state_key):
        raise ApplyRefused("state_key")
    if not BACKEND.fullmatch(plan.backend):
        raise ApplyRefused("backend")
    if not DIGEST.fullmatch(plan.plan_digest):
        raise ApplyRefused("plan_digest")
    if not FULL_SHA.fullmatch(plan.source_sha):
        raise ApplyRefused("source_sha")
    if plan.created_at.tzinfo is None or plan.expires_at <= plan.created_at:
        raise ApplyRefused("plan_expiry")


__all__ = [
    "ApplyRefused",
    "ApplyStore",
    "ApprovalEvidence",
    "ApprovalSource",
    "HELD_REASON",
    "INTERRUPTED_REASON",
    "Operation",
    "Recovered",
    "PlanRecord",
    "PlanSummary",
    "SimulatedApplyService",
    "TimelineEvent",
]
