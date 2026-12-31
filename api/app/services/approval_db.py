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
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Connection, Engine, func, insert, select
from sqlalchemy.exc import IntegrityError

from app.auth.rbac import target_role
from app.db.schema import approvals, plan_records, project_memberships, requests, simulated_runs, users
from app.services.approval_policy import (
    APPROVAL_TTL,
    REASON_LIMIT,
    DecisionFacts,
    PlanSummary,
    Principal,
    decision_refusal,
)
from app.services.audit import record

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
) -> uuid.UUID:
    """Store the metadata of a new saved plan as the newest plan of its request. Raises ValueError on bad input."""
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
    already = (
        conn.execute(select(approvals.c.id).where(approvals.c.plan_record_id == plan_record_id)).first() is not None
    )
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
                select(plan_records.c.id, plan_records.c.plan_digest, plan_records.c.expires_at)
                .where(plan_records.c.request_id == request_uuid)
                .order_by(plan_records.c.sequence.desc())
                .limit(1)
            ).first()
            if latest is None or latest.plan_digest != plan_digest or latest.expires_at <= now:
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
        return GateEvidence(
            request_id=request_id,
            plan_digest=plan_digest,
            approver=str(approval.approver_user_id),
            approval_id=str(approval.id),
        )
