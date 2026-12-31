"""Serialized simulated apply (G03, master §8 and §17.13). Simulated only: no Terraform, no cloud, no network.

Checks run in this order, before any dispatch. Each refusal records one audit event with a fixed reason:
1. The state key is not held after an earlier partial failure (a corrective plan is needed).
2. The source binding matches the project expectation (wrong branch, tenant, account, role, backend, ref).
3. The plan is for this state key and this exact source commit, is not expired, and is the latest plan for its
   request (a replaced plan is refused). A plan digest that already failed is never accepted again.
4. The approval gate grants this exact plan digest and the approver is not the requester (no self-approval).
5. Dispatch goes through the G01 dispatcher and run registry.

One active operation runs per state key. A second operation is queued, and the active run is never cancelled.
A verified callback with outcome `succeeded` starts the next queued operation after re-checking it. A verified
callback with outcome `failed` is a partial failure: the state is held, queued operations are held, nothing is
retried and nothing is redispatched. A corrective plan with a new digest and a new approval is needed to release it.

The audit trail is the ordered list of timeline events. Events hold ids, fixed reasons, outcomes and integer
counts only. Never a plan, a state value, a secret or free text.
"""

from __future__ import annotations

import re
import threading
import uuid
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import count
from types import MappingProxyType
from typing import Protocol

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

HELD_REASON = "state held after partial failure"


class ApplyRefused(Exception):
    """An operation was refused before any dispatch. `reason` is a fixed string."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"apply refused: {reason}")
        self.reason = reason


@dataclass(frozen=True)
class PlanRecord:
    """Metadata of a saved plan. The digest identifies the plan. No plan content is stored here."""

    request_id: str
    state_key: str
    plan_digest: str
    source_sha: str
    requested_by: str
    expires_at: datetime


@dataclass(frozen=True)
class ApprovalEvidence:
    request_id: str
    plan_digest: str
    approver: str


class ApprovalGate(Protocol):
    """The approval path (G02). Returns the approval for a request and plan digest, or None."""

    def approval_for(self, request_id: str, plan_digest: str) -> ApprovalEvidence | None: ...


class NoApprovalGate:
    """Default gate. It grants nothing, so every apply is refused until the G02 approval path is wired in."""

    def approval_for(self, request_id: str, plan_digest: str) -> ApprovalEvidence | None:
        return None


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


class SimulatedApplyService:
    """In-memory, thread safe. Persistence belongs to the database stage, not to this simulation."""

    def __init__(
        self,
        dispatcher: SimulatedDispatcher,
        approval_gate: ApprovalGate | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._dispatcher = dispatcher
        self._gate: ApprovalGate = approval_gate if approval_gate is not None else NoApprovalGate()
        self._clock = clock if clock is not None else (lambda: datetime.now(UTC))
        self._lock = threading.Lock()
        self._seq = count(1)
        self._ops: dict[str, Operation] = {}
        self._active: dict[str, str] = {}
        self._queue: dict[str, deque[str]] = {}
        self._held: dict[str, str] = {}
        self._latest_plan: dict[str, str] = {}
        self._failed_digests: set[str] = set()
        self._by_run: dict[int, str] = {}
        self._events: list[TimelineEvent] = []

    # ---- plans -------------------------------------------------------------------------------------------

    def register_plan(self, plan: PlanRecord) -> None:
        """A new saved plan replaces the earlier plan of the same request. The earlier digest is no longer accepted."""
        _check_plan_shape(plan)
        with self._lock:
            self._latest_plan[plan.request_id] = plan.plan_digest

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
                self._check_approval(plan)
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
                self._event(None, "callback_refused", reason="unknown run")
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
        """Release a held state with a corrective plan. The plan must be new, latest, unexpired and approved."""
        _check_plan_shape(corrective)
        with self._lock:
            if state_key not in self._held:
                raise ApplyRefused("state not held")
            if corrective.state_key != state_key:
                raise ApplyRefused("state key")
            if corrective.plan_digest in self._failed_digests:
                raise ApplyRefused("plan already failed")
            if self._latest_plan.get(corrective.request_id) != corrective.plan_digest:
                raise ApplyRefused("plan replaced")
            if corrective.expires_at <= self._clock():
                raise ApplyRefused("plan expired")
            del self._held[state_key]
            self._events.append(TimelineEvent(next(self._seq), None, "hold_released", "released", None, None, None))

    # ---- read model --------------------------------------------------------------------------------------

    def timeline(self, operation_id: str, *, project_slug: str) -> tuple[str, tuple[TimelineEvent, ...]]:
        """Status and ordered events of one operation, scoped to its project. Unknown or foreign ids raise."""
        with self._lock:
            op = self._ops.get(operation_id)
            if op is None or op.project_slug != project_slug:
                raise ApplyRefused("unknown operation")
            events = tuple(event for event in self._events if event.operation_id == operation_id)
            return op.status, events

    def audit_events(self) -> tuple[TimelineEvent, ...]:
        with self._lock:
            return tuple(self._events)

    # ---- internals (caller holds the lock) ---------------------------------------------------------------

    def _event(
        self,
        op: Operation | None,
        event: str,
        *,
        reason: str | None = None,
        summary: Mapping[str, int] | None = None,
    ) -> None:
        operation_id = op.operation_id if op is not None else None
        status = op.status if op is not None else "unknown"
        run_id = op.run_id if op is not None else None
        self._events.append(
            TimelineEvent(
                seq=next(self._seq),
                operation_id=operation_id,
                event=event,
                status=status,
                reason=reason,
                run_id=run_id,
                summary=summary,
            )
        )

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
        if self._latest_plan.get(plan.request_id) is None:
            raise ApplyRefused("plan unknown")
        if plan.source_sha != binding.source_sha:
            raise ApplyRefused("stale commit")
        if plan.plan_digest in self._failed_digests:
            raise ApplyRefused("plan already failed")
        if self._latest_plan.get(plan.request_id) != plan.plan_digest:
            raise ApplyRefused("plan replaced")
        if plan.expires_at <= now:
            raise ApplyRefused("plan expired")

    def _check_approval(self, plan: PlanRecord) -> ApprovalEvidence:
        evidence = self._gate.approval_for(plan.request_id, plan.plan_digest)
        if evidence is None:
            raise ApplyRefused("approval missing")
        if evidence.request_id != plan.request_id or evidence.plan_digest != plan.plan_digest:
            raise ApplyRefused("approval does not match plan")
        if evidence.approver == plan.requested_by:
            raise ApplyRefused("self approval")
        return evidence

    def _start(self, op: Operation) -> None:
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
            self._refuse(op, "secret-like value")
            raise ApplyRefused("secret-like value") from error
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
                self._check_binding(op.binding, op.expectation)
                self._check_plan(op.plan, op.binding, self._clock())
                self._check_approval(op.plan)
            except ApplyRefused as refusal:
                self._refuse(op, refusal.reason)
                continue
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


def _check_plan_shape(plan: PlanRecord) -> None:
    if not REQUEST_ID.fullmatch(plan.request_id):
        raise ApplyRefused("request id")
    if not STATE_KEY.fullmatch(plan.state_key):
        raise ApplyRefused("state key")
    if not DIGEST.fullmatch(plan.plan_digest):
        raise ApplyRefused("plan digest")
    if not FULL_SHA.fullmatch(plan.source_sha):
        raise ApplyRefused("source sha")
    if plan.expires_at.tzinfo is None:
        raise ApplyRefused("plan expiry")


__all__ = [
    "ApplyRefused",
    "ApprovalEvidence",
    "ApprovalGate",
    "NoApprovalGate",
    "Operation",
    "PlanRecord",
    "SimulatedApplyService",
    "TimelineEvent",
    "HELD_REASON",
]
