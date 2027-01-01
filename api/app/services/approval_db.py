"""PostgreSQL path for saved plans, approvals and the apply gate (G02). Rules come from approval_policy.

- record_plan writes one plan_records row for the newest plan of a request. Plan content never enters the database,
  only the digest, the commit, four counts and the expiry. The simulated plan job is the caller.
- decide records one decision. It locks the request row, sets sbe.user_id for the database trigger (migration 0011),
  checks the approver against the target role, and writes one approvals row. Refusals are audited and returned, not
  raised, so the audit row is committed.
- DbApprovalGate is the ApprovalGate that simulated apply (G03) asks. It returns evidence only for the latest plan of
  the request, an approved and unexpired decision, the exact digest, and an approval no simulated run has used yet.

Replay is stopped by the database: simulated_runs.approval_id is unique. The gate only reports whether that use exists.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, func, insert, select
from sqlalchemy.exc import IntegrityError

from app.auth.rbac import target_role
from app.db.schema import (
    approvals,
    local_commits,
    plan_artifacts,
    plan_records,
    project_memberships,
    requests,
    simulated_runs,
    stacks,
    targets,
    users,
)
from app.services.approval_policy import (
    APPROVAL_TTL,
    REASON_LIMIT,
    DecisionFacts,
    PlanSummary,
    Principal,
    decision_refusal,
)
from app.services.audit import record
from app.services.plan_execution import PlanExecutor
from app.services.simulated_plan import (
    PLAN_POLICY_VERSION,
    PLAN_TTL,
    PlanBinding,
    PlanRunFailed,
    PlanSource,
    dispatch_key,
    inputs_digest,
    stale_reason,
)

_SHA256 = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_STATE_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
APPROVER_TARGET_ROLE = "approver"


@dataclass(frozen=True)
class GateEvidence:
    """The approval the apply gate hands to simulated apply. Same field names as simulated_apply.ApprovalEvidence."""

    request_id: str
    plan_digest: str
    approver: str  # the approver's user id, the value the requester is compared with
    approval_id: str  # the approvals row this evidence came from; simulated apply records it as the one use


@dataclass(frozen=True)
class DecisionResult:
    approval_id: uuid.UUID | None
    refusal: str | None  # a fixed reason code, or None when recorded


def record_plan(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    request_code: str,
    run_id: uuid.UUID,
    local_commit_id: uuid.UUID,
    commit_sha: str,
    plan_sha256: str,
    target_id: uuid.UUID,
    state_key_ref: str,
    summary: PlanSummary,
    expires_at: datetime,
    now: datetime,
    summary_extra: Mapping[str, Any] | None = None,
) -> uuid.UUID:
    """Store the metadata of a new saved plan as the newest plan of its request. Raises ValueError on bad input.

    summary_extra holds sanitized fields only (resource kinds, inputs digest, simulated label), never the raw plan.
    """
    if not _COMMIT.fullmatch(commit_sha) or not _SHA256.fullmatch(plan_sha256):
        raise ValueError("commit and plan digest must be lowercase hex of the expected length")
    if not _STATE_KEY.fullmatch(state_key_ref):
        raise ValueError("state_key_ref must be a reference name, never a state value")
    if expires_at <= now:
        raise ValueError("a saved plan must expire after it is recorded")
    request = conn.execute(
        select(requests.c.id, requests.c.target_id)
        .where(requests.c.project_id == project_id, requests.c.code == request_code)
        .with_for_update()
    ).first()
    if request is None:
        raise ValueError("unknown request")
    if request.target_id != target_id:
        raise ValueError("the plan target must be the request target")
    newest = conn.execute(
        select(func.coalesce(func.max(plan_records.c.sequence), 0)).where(plan_records.c.request_id == request.id)
    ).scalar_one()
    plan_id = conn.execute(
        insert(plan_records)
        .values(
            project_id=project_id,
            request_id=request.id,
            sequence=int(newest) + 1,
            run_id=run_id,
            local_commit_id=local_commit_id,
            commit_sha=commit_sha,
            plan_digest=plan_sha256,
            target_id=target_id,
            state_key_ref=state_key_ref,
            summary={
                **dict(summary_extra or {}),
                "create": summary.create,
                "change": summary.change,
                "replace": summary.replace,
                "destroy": summary.destroy,
            },
            expires_at=expires_at,
            created_at=now,
        )
        .returning(plan_records.c.id)
    ).scalar_one()
    return plan_id


def decide(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    plan_record_id: uuid.UUID,
    approver_user_id: uuid.UUID,
    decision: str,
    reason: str,
    now: datetime,
    audit_login: str,
) -> DecisionResult:
    """Record one decision on one plan, or the fixed reason it is refused. Runs in the caller's transaction."""
    request_row = conn.execute(
        select(
            plan_records.c.request_id,
            plan_records.c.sequence,
            plan_records.c.plan_digest,
            plan_records.c.commit_sha,
            plan_records.c.target_id,
            plan_records.c.expires_at,
            requests.c.created_by_user_id,
        )
        .select_from(plan_records.join(requests, requests.c.id == plan_records.c.request_id))
        .where(plan_records.c.id == plan_record_id, plan_records.c.project_id == project_id)
        .with_for_update(of=requests)
    ).first()
    if request_row is None:
        return _refused(conn, project_id, None, audit_login, "unknown_plan", decision)
    # The migration 0011 trigger compares this value with the approver it is inserting.
    conn.execute(select(func.set_config("sbe.user_id", str(approver_user_id), True)))
    newest = conn.execute(
        select(func.max(plan_records.c.sequence)).where(plan_records.c.request_id == request_row.request_id)
    ).scalar_one()
    existing = conn.execute(
        select(approvals.c.id, approvals.c.decision, approvals.c.approver_user_id, approvals.c.expires_at).where(
            approvals.c.plan_record_id == plan_record_id
        )
    ).first()
    # The same decision by the same approver again (a double click or a retry) is not a new decision. It gets the
    # same result only after the authority and freshness checks below pass. A different decision is refused.
    same = existing is not None and existing.decision == decision and existing.approver_user_id == approver_user_id
    already = existing is not None and not same
    user = conn.execute(select(users.c.status).where(users.c.id == approver_user_id)).scalar_one_or_none()
    member_role = conn.execute(
        select(project_memberships.c.role).where(
            project_memberships.c.project_id == project_id, project_memberships.c.user_id == approver_user_id
        )
    ).scalar_one_or_none()
    permitted = False
    if user == "active" and member_role is not None:
        role = target_role(conn, project_id, request_row.target_id, approver_user_id, member_role)
        permitted = role == APPROVER_TARGET_ROLE
    facts = DecisionFacts(
        decision=decision,
        now=now,
        plan_known=True,
        plan_expires_at=request_row.expires_at,
        is_latest_plan=int(newest or 0) == request_row.sequence,
        already_decided=already,
        requester_id=None if request_row.created_by_user_id is None else str(request_row.created_by_user_id),
        approver=Principal(str(approver_user_id), "human", frozenset({APPROVER_TARGET_ROLE} if permitted else set())),
        approver_permitted=permitted,
    )
    refusal = decision_refusal(facts)
    if refusal is not None:
        return _refused(conn, project_id, request_row.request_id, audit_login, refusal, decision)
    if same:
        if existing.expires_at > now:
            return DecisionResult(approval_id=existing.id, refusal=None)
        return _refused(conn, project_id, request_row.request_id, audit_login, "already_decided", decision)
    try:
        approval_id = conn.execute(
            insert(approvals)
            .values(
                project_id=project_id,
                request_id=request_row.request_id,
                plan_record_id=plan_record_id,
                plan_digest=request_row.plan_digest,
                commit_sha=request_row.commit_sha,
                approver_user_id=approver_user_id,
                decision=decision,
                reason=reason[:REASON_LIMIT] or None,
                created_at=now,
                expires_at=min(request_row.expires_at, now + APPROVAL_TTL),
            )
            .returning(approvals.c.id)
        ).scalar_one()
    except IntegrityError:
        return _refused(conn, project_id, request_row.request_id, audit_login, "already_decided", decision)
    record(
        conn,
        project_id=project_id,
        actor_type="user",
        actor_id=audit_login,
        action="approval.decided",
        outcome="allowed",
        request_id=request_row.request_id,
        detail={"decision": decision, "plan_sequence": request_row.sequence},
    )
    return DecisionResult(approval_id=approval_id, refusal=None)


def _refused(
    conn: Connection,
    project_id: uuid.UUID,
    request_id: uuid.UUID | None,
    audit_login: str,
    refusal: str,
    decision: str,
) -> DecisionResult:
    record(
        conn,
        project_id=project_id,
        actor_type="user",
        actor_id=audit_login,
        action="approval.refused",
        outcome="denied",
        request_id=request_id,
        detail={"decision": decision, "reason": refusal},
    )
    return DecisionResult(approval_id=None, refusal=refusal)


# ---- Simulated saved plan (G04). Produced here; no Terraform runs. Every output is labelled simulated. ----


@dataclass(frozen=True)
class RequestFacts:
    request_id: uuid.UUID
    code: str
    target_id: uuid.UUID
    target_key: str
    operation: str
    resource_type: str
    configuration: dict[str, Any]
    state_key_ref: str | None
    local_commit_id: uuid.UUID | None
    commit_sha: str | None
    base_sha: str | None
    requested_by_user_id: uuid.UUID | None


@dataclass(frozen=True)
class PlanCreate:
    """One simulated plan run. plan_id is set when a plan was written; failure is set when the run failed."""

    plan_id: uuid.UUID | None
    created: bool
    failure: str | None  # a fixed reason: a technical failure of the run, never a rejection
    refusal: str | None = None  # a precondition that stopped the run before it started (no run row is written)


@dataclass(frozen=True)
class PlanView:
    plan_id: uuid.UUID
    sequence: int
    plan_digest: str
    commit_sha: str
    target_id: uuid.UUID
    target_key: str
    state_key_ref: str
    expires_at: datetime
    counts: dict[str, int]
    resource_kinds: tuple[str, ...]
    requested_by_user_id: uuid.UUID | None
    approval_decision: str | None
    approval_approver_id: uuid.UUID | None
    approval_expires_at: datetime | None
    approval_reason: str | None
    stored: PlanBinding = field(repr=False)
    is_latest: bool = True


def request_facts(conn: Connection, project_id: uuid.UUID, code: str, *, lock: bool = False) -> RequestFacts | None:
    query = (
        select(
            requests.c.id,
            requests.c.code,
            requests.c.target_id,
            targets.c.key.label("target_key"),
            requests.c.operation,
            requests.c.resource_type,
            requests.c.configuration,
            stacks.c.state_key_ref,
            requests.c.created_by_user_id,
        )
        .select_from(
            requests.join(targets, targets.c.id == requests.c.target_id).outerjoin(
                stacks, stacks.c.id == requests.c.stack_id
            )
        )
        .where(requests.c.project_id == project_id, requests.c.code == code)
    )
    if lock:
        query = query.with_for_update(of=requests)
    row = conn.execute(query).first()
    if row is None:
        return None
    commit = conn.execute(
        select(local_commits.c.id, local_commits.c.commit_sha, local_commits.c.base_sha)
        .where(local_commits.c.request_id == row.id)
        .order_by(local_commits.c.created_at.desc())
        .limit(1)
    ).first()
    return RequestFacts(
        request_id=row.id,
        code=row.code,
        target_id=row.target_id,
        target_key=row.target_key,
        operation=row.operation,
        resource_type=row.resource_type,
        configuration=dict(row.configuration or {}),
        state_key_ref=row.state_key_ref,
        local_commit_id=None if commit is None else commit.id,
        commit_sha=None if commit is None else commit.commit_sha,
        base_sha=None if commit is None else commit.base_sha,
        requested_by_user_id=row.created_by_user_id,
    )


def current_binding(facts: RequestFacts) -> PlanBinding | None:
    """What the request is now. None when it has no commit or no state identity (then no plan can be current)."""
    if facts.commit_sha is None or facts.state_key_ref is None:
        return None
    return PlanBinding(
        commit_sha=facts.commit_sha,
        target_id=str(facts.target_id),
        state_key_ref=facts.state_key_ref,
        inputs_digest=inputs_digest(facts.operation, facts.resource_type, facts.configuration),
        policy_version=PLAN_POLICY_VERSION,
    )


def create_simulated_plan(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    code: str,
    executor: PlanExecutor,
    now: datetime,
    audit_login: str,
) -> PlanCreate:
    """Run the simulated plan for a request's newest commit and write it once. Runs in the caller's transaction.

    A retry for the same commit and inputs returns the plan already written (no second plan). A technical failure of
    the run is recorded as a failed run with its reason; it writes no plan and records no decision.
    """
    facts = request_facts(conn, project_id, code, lock=True)
    if facts is None:
        return PlanCreate(plan_id=None, created=False, failure=None, refusal="unknown_request")
    if facts.local_commit_id is None or facts.commit_sha is None or facts.base_sha is None:
        return PlanCreate(plan_id=None, created=False, failure=None, refusal="no_local_commit")
    if facts.state_key_ref is None:
        return PlanCreate(plan_id=None, created=False, failure=None, refusal="state_identity_missing")
    inputs = inputs_digest(facts.operation, facts.resource_type, facts.configuration)
    prefix = f"plan:{facts.local_commit_id}:{inputs}:"
    existing = conn.execute(
        select(plan_records.c.id)
        .select_from(plan_records.join(simulated_runs, simulated_runs.c.id == plan_records.c.run_id))
        .where(
            plan_records.c.request_id == facts.request_id,
            plan_records.c.local_commit_id == facts.local_commit_id,
            simulated_runs.c.dispatch_key.like(prefix + "%"),
        )
        .order_by(plan_records.c.sequence.desc())
        .limit(1)
    ).scalar_one_or_none()
    if existing is not None:
        return PlanCreate(plan_id=existing, created=False, failure=None)
    attempts = conn.execute(
        select(func.count())
        .select_from(simulated_runs)
        .where(
            simulated_runs.c.request_id == facts.request_id,
            simulated_runs.c.dispatch_key.like(prefix + "%"),
        )
    ).scalar_one()
    key = dispatch_key(str(facts.local_commit_id), inputs, int(attempts) + 1)
    source = PlanSource(
        request_code=facts.code,
        operation=facts.operation,
        resource_type=facts.resource_type,
        configuration=facts.configuration,
        target_id=str(facts.target_id),
        state_key_ref=facts.state_key_ref,
        local_commit_id=str(facts.local_commit_id),
        commit_sha=facts.commit_sha,
        base_sha=facts.base_sha,
    )
    try:
        plan = executor.plan(source)
    except PlanRunFailed as failed:
        conn.execute(
            insert(simulated_runs).values(
                project_id=project_id,
                request_id=facts.request_id,
                local_commit_id=facts.local_commit_id,
                kind="plan",
                status="failed",
                state_key_ref=facts.state_key_ref,
                dispatch_key=key,
                summary={"simulated": True, "reason": failed.reason},
                created_at=now,
                finished_at=now,
            )
        )
        record(
            conn,
            project_id=project_id,
            actor_type="user",
            actor_id=audit_login,
            action="plan.run_failed",
            outcome="denied",
            request_id=facts.request_id,
            detail={"reason": failed.reason, "simulated": True},
        )
        return PlanCreate(plan_id=None, created=False, failure=failed.reason)
    run_id = conn.execute(
        insert(simulated_runs)
        .values(
            project_id=project_id,
            request_id=facts.request_id,
            local_commit_id=facts.local_commit_id,
            kind="plan",
            status="succeeded",
            state_key_ref=facts.state_key_ref,
            dispatch_key=key,
            summary={"simulated": True},
            created_at=now,
            finished_at=now,
        )
        .returning(simulated_runs.c.id)
    ).scalar_one()
    plan_id = record_plan(
        conn,
        project_id=project_id,
        request_code=facts.code,
        run_id=run_id,
        local_commit_id=facts.local_commit_id,
        commit_sha=facts.commit_sha,
        plan_sha256=plan.plan_digest,
        target_id=facts.target_id,
        state_key_ref=facts.state_key_ref,
        summary=PlanSummary(**plan.counts),
        expires_at=now + PLAN_TTL,
        now=now,
        summary_extra={
            "resource_kinds": list(plan.resource_kinds),
            "inputs_digest": plan.inputs_digest,
            "policy_version": PLAN_POLICY_VERSION,
            "simulated": True,
        },
    )
    conn.execute(
        insert(plan_artifacts).values(
            project_id=project_id,
            request_id=facts.request_id,
            plan_record_id=plan_id,
            artifact=plan.artifact,
            created_at=now,
        )
    )
    record(
        conn,
        project_id=project_id,
        actor_type="user",
        actor_id=audit_login,
        action="plan.created",
        outcome="allowed",
        request_id=facts.request_id,
        detail={"plan_sequence_created": True, "simulated": True},
    )
    return PlanCreate(plan_id=plan_id, created=True, failure=None)


def latest_plan_view(conn: Connection, project_id: uuid.UUID, code: str) -> tuple[RequestFacts, PlanView] | None:
    """The newest plan of a request, with its approval, and the request facts it is compared with."""
    facts = request_facts(conn, project_id, code)
    if facts is None:
        return None
    row = conn.execute(
        select(
            plan_records.c.id,
            plan_records.c.sequence,
            plan_records.c.plan_digest,
            plan_records.c.commit_sha,
            plan_records.c.target_id,
            plan_records.c.state_key_ref,
            plan_records.c.expires_at,
            plan_records.c.summary,
        )
        .where(plan_records.c.request_id == facts.request_id)
        .order_by(plan_records.c.sequence.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    approval = conn.execute(
        select(approvals.c.decision, approvals.c.approver_user_id, approvals.c.expires_at, approvals.c.reason).where(
            approvals.c.plan_record_id == row.id
        )
    ).first()
    summary = dict(row.summary or {})
    view = PlanView(
        plan_id=row.id,
        sequence=row.sequence,
        plan_digest=row.plan_digest,
        commit_sha=row.commit_sha,
        target_id=row.target_id,
        target_key=facts.target_key,
        state_key_ref=row.state_key_ref,
        expires_at=row.expires_at,
        counts={key: int(summary.get(key, 0)) for key in ("create", "change", "replace", "destroy")},
        resource_kinds=tuple(str(kind) for kind in summary.get("resource_kinds", [])),
        requested_by_user_id=facts.requested_by_user_id,
        approval_decision=None if approval is None else approval.decision,
        approval_approver_id=None if approval is None else approval.approver_user_id,
        approval_expires_at=None if approval is None else approval.expires_at,
        approval_reason=None if approval is None else approval.reason,
        stored=PlanBinding(
            commit_sha=row.commit_sha,
            target_id=str(row.target_id),
            state_key_ref=row.state_key_ref,
            inputs_digest=str(summary.get("inputs_digest", "")),
            policy_version=str(summary.get("policy_version", "")),
        ),
        is_latest=True,
    )
    return facts, view


def plan_stale_reason(conn: Connection, project_id: uuid.UUID, plan_record_id: uuid.UUID) -> str | None:
    """Why this plan no longer applies to the request, or None. Expiry is checked separately, not here."""
    plan_request = conn.execute(
        select(plan_records.c.request_id, requests.c.code)
        .select_from(plan_records.join(requests, requests.c.id == plan_records.c.request_id))
        .where(plan_records.c.id == plan_record_id, plan_records.c.project_id == project_id)
    ).first()
    if plan_request is None:
        return "superseded"
    view = latest_plan_view(conn, project_id, plan_request.code)
    if view is None:
        return "superseded"
    facts, latest = view
    if latest.plan_id != plan_record_id:
        return "superseded"
    return stale_reason(latest.stored, current_binding(facts), is_latest=True)


def refuse_decision(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    request_id: uuid.UUID | None,
    audit_login: str,
    refusal: str,
    decision: str,
) -> DecisionResult:
    """Record a refusal decided outside decide() (for example a stale plan). Audited, and returned, not raised."""
    return _refused(conn, project_id, request_id, audit_login, refusal, decision)


class DbApprovalGate:
    """The ApprovalGate that simulated apply asks. Read only: it never records a use."""

    def __init__(self, engine: Engine, project_id: uuid.UUID, clock: Callable[[], datetime] | None = None) -> None:
        self._engine = engine
        self._project_id = project_id
        self._clock = clock or (lambda: datetime.now(UTC))

    def approval_for(self, request_id: str, plan_digest: str) -> GateEvidence | None:
        now = self._clock()
        with self._engine.connect() as conn:
            request_uuid = conn.execute(
                select(requests.c.id).where(requests.c.project_id == self._project_id, requests.c.code == request_id)
            ).scalar_one_or_none()
            if request_uuid is None:
                return None
            latest = conn.execute(
                select(
                    plan_records.c.id, plan_records.c.plan_digest, plan_records.c.expires_at, plan_records.c.target_id
                )
                .where(plan_records.c.request_id == request_uuid)
                .order_by(plan_records.c.sequence.desc())
                .limit(1)
            ).first()
            if latest is None or latest.plan_digest != plan_digest or latest.expires_at <= now:
                return None
            # Freshness is rechecked at consumption: a commit, target, state or policy change after approval refuses it.
            if plan_stale_reason(conn, self._project_id, latest.id) is not None:
                return None
            approval = conn.execute(
                select(approvals.c.id, approvals.c.approver_user_id, approvals.c.expires_at).where(
                    approvals.c.plan_record_id == latest.id,
                    approvals.c.decision == "approved",
                    approvals.c.expires_at > now,
                )
            ).first()
            if approval is None:
                return None
            used = conn.execute(select(simulated_runs.c.id).where(simulated_runs.c.approval_id == approval.id)).first()
            if used is not None:
                return None
            # The approver must still be active and still an approver for this target. Checked again at consumption.
            approver_status = conn.execute(
                select(users.c.status).where(users.c.id == approval.approver_user_id)
            ).scalar_one_or_none()
            member_role = conn.execute(
                select(project_memberships.c.role).where(
                    project_memberships.c.project_id == self._project_id,
                    project_memberships.c.user_id == approval.approver_user_id,
                )
            ).scalar_one_or_none()
            if approver_status != "active" or member_role is None:
                return None
            if target_role(conn, self._project_id, latest.target_id, approval.approver_user_id, member_role) != (
                APPROVER_TARGET_ROLE
            ):
                return None
        return GateEvidence(
            request_id=request_id,
            plan_digest=plan_digest,
            approver=str(approval.approver_user_id),
            approval_id=str(approval.id),
        )
