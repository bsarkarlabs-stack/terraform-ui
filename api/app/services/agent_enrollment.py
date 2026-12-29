"""Agent enrollment, session registration and session revocation (Stage E, E.12).

Rules:
- An enrollment code is created by a project admin, is bound to one project, is single use and expires after
  ENROLLMENT_TTL (24 hours). Only its SHA-256 digest is stored. The plain code is returned once, to the caller.
- register_agent consumes a code: the code must belong to the project named in the call, must be unused and must not
  be expired. The row is locked while it is checked, so two registrations cannot use one code. A refusal gives one
  generic message, so a caller cannot learn whether a code exists in another project.
- A registered session expires after the configured session lifetime. Revoking an agent closes all of its open
  sessions and releases every open lease of them in the same transaction (the lease, its attempt and its job).
  The existing sweep then returns the claimed request to Pending.
- No function here logs or audits a code or a digest.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Connection, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db.schema import (
    agent_enrollments,
    agent_sessions,
    agents,
    job_attempts,
    jobs,
    leases,
    platform_events,
)
from app.domain.agent_source import DEFAULT_SOURCE
from app.services.agent_sessions import SESSION_RELEASE_REASON
from app.services.audit import record as audit_record

ENROLLMENT_TTL = timedelta(hours=24)
CODE_BYTES = 24  # 32 URL-safe characters
GENERIC_REFUSAL = "The enrollment code is not valid for this project."
OPEN_ATTEMPT_STATUSES = ("claimed", "running")


class EnrollmentError(ValueError):
    """A registration refused for the agent. `reason` is a fixed word for the audit row; `str()` is the generic text
    shown to the agent, which names no code or project."""

    def __init__(self, reason: str) -> None:
        super().__init__(GENERIC_REFUSAL)
        self.reason = reason


@dataclass(frozen=True)
class NewEnrollment:
    code: str  # shown once; never stored
    expires_at: datetime


@dataclass(frozen=True)
class RegisteredSession:
    session_id: uuid.UUID
    agent_id: uuid.UUID
    expires_at: datetime


def new_code() -> str:
    return secrets.token_urlsafe(CODE_BYTES)


def code_digest(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def create_enrollment(
    conn: Connection, *, project_id: uuid.UUID, user_id: uuid.UUID, login: str, now: datetime
) -> NewEnrollment:
    """Create one enrollment code for a project. The caller is an admin of the project (checked by the router)."""
    code = new_code()
    expires_at = now + ENROLLMENT_TTL
    conn.execute(
        agent_enrollments.insert().values(
            project_id=project_id,
            code_digest=code_digest(code),
            created_by_user_id=user_id,
            created_at=now,
            expires_at=expires_at,
        )
    )
    audit_record(
        conn,
        project_id=project_id,
        actor_type="user",
        actor_id=login,
        action="agent.enrollment_created",
        outcome="allowed",
        target_type="project",
        target_id=str(project_id),
        detail={"expires_in_hours": int(ENROLLMENT_TTL.total_seconds() // 3600)},
    )
    return NewEnrollment(code=code, expires_at=expires_at)


def register_session(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    agent_name: str,
    enrollment_code: str,
    now: datetime,
    session_ttl: timedelta,
) -> RegisteredSession:
    """Consume a valid enrollment code and create the agent and its session, in one transaction.

    Raises EnrollmentError when the code is missing, belongs to another project, is used, or is expired. No session
    is created in that case. The caller writes the refusal audit row (record_refusal) in its own transaction,
    because this transaction is rolled back when the error leaves it."""
    if not enrollment_code:
        raise EnrollmentError("missing_code")
    enrollment = conn.execute(
        select(agent_enrollments.c.id, agent_enrollments.c.used_at, agent_enrollments.c.expires_at)
        .where(
            agent_enrollments.c.code_digest == code_digest(enrollment_code),
            agent_enrollments.c.project_id == project_id,
        )
        .with_for_update()
    ).first()
    if enrollment is None:
        raise EnrollmentError("unknown_code")
    if enrollment.used_at is not None:
        raise EnrollmentError("used_code")
    if now >= enrollment.expires_at:
        raise EnrollmentError("expired_code")

    agent_id = conn.execute(
        pg_insert(agents)
        .values(project_id=project_id, name=agent_name, principal_ref="mcp-enrolled")
        .on_conflict_do_nothing(index_elements=["project_id", "name"])
        .returning(agents.c.id)
    ).scalar_one_or_none()
    if agent_id is None:
        agent_id = conn.execute(
            select(agents.c.id).where(agents.c.project_id == project_id, agents.c.name == agent_name)
        ).scalar_one()

    expires_at = now + session_ttl
    session_id = conn.execute(
        agent_sessions.insert()
        .values(
            project_id=project_id,
            agent_id=agent_id,
            execution_mode="manual_ide",
            source=DEFAULT_SOURCE,
            status="active",
            last_heartbeat_at=now,
            expires_at=expires_at,
        )
        .returning(agent_sessions.c.id)
    ).scalar_one()
    conn.execute(
        update(agent_enrollments)
        .where(agent_enrollments.c.id == enrollment.id)
        .values(used_at=now, used_by_agent_session_id=session_id)
    )
    audit_record(
        conn,
        project_id=project_id,
        actor_type="agent",
        actor_id=agent_name,
        action="agent.registered",
        outcome="allowed",
        target_type="agent_session",
        target_id=str(session_id),
        detail={"expires_in_hours": int(session_ttl.total_seconds() // 3600)},
    )
    return RegisteredSession(session_id=session_id, agent_id=agent_id, expires_at=expires_at)


def revoke_session(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    session_id: uuid.UUID,
    reason: str,
    now: datetime,
    actor_login: str,
) -> dict[str, Any] | None:
    """Revoke the agent that owns one session of the project. Returns None when the session is not in the project
    (the router answers 404). Audited, and all of it happens in this one transaction.

    A claim opens its own session row for the same agent name, so the agent's open leases can sit on sessions other
    than the enrollment session. Every open session of the agent is therefore closed, and every open lease of those
    sessions is released: the lease row, its attempt and its job are closed here, so no lease stays usable and the
    attempt does not block the next claim. The request itself returns to Pending on the next recovery pass (sweep),
    which sees a claimed request without a lease."""
    row = conn.execute(
        select(agent_sessions.c.id, agent_sessions.c.agent_id)
        .where(agent_sessions.c.id == session_id, agent_sessions.c.project_id == project_id)
        .with_for_update()
    ).first()
    if row is None:
        return None
    agent_session_rows = conn.execute(
        select(agent_sessions.c.id, agent_sessions.c.status)
        .where(agent_sessions.c.agent_id == row.agent_id, agent_sessions.c.project_id == project_id)
        .with_for_update()
    ).all()
    open_session_ids = [item.id for item in agent_session_rows if item.status != "closed"]
    released = 0
    if open_session_ids:
        conn.execute(
            update(agent_sessions)
            .where(agent_sessions.c.id.in_(open_session_ids))
            .values(status="closed", ended_at=now, revoked_at=now, revoked_reason=reason)
        )
        released = _release_open_leases(
            conn, project_id=project_id, session_ids=open_session_ids, now=now, actor_login=actor_login
        )
    audit_record(
        conn,
        project_id=project_id,
        actor_type="user",
        actor_id=actor_login,
        action="agent.revoked",
        outcome="allowed",
        target_type="agent_session",
        target_id=str(session_id),
        detail={"reason": reason, "sessions_closed": len(open_session_ids), "leases_released": released},
    )
    return {"session_id": str(session_id), "status": "closed", "revoked_at": now.isoformat()}


def _release_open_leases(
    conn: Connection,
    *,
    project_id: uuid.UUID,
    session_ids: list[uuid.UUID],
    now: datetime,
    actor_login: str,
) -> int:
    """Release every open lease of the given sessions, with its open attempt and job. Returns how many were released."""
    open_leases = conn.execute(
        select(leases.c.id, leases.c.job_attempt_id, leases.c.request_id, leases.c.agent_session_id)
        .where(leases.c.agent_session_id.in_(session_ids), leases.c.released_at.is_(None))
        .with_for_update()
    ).all()
    for item in open_leases:
        conn.execute(
            update(leases).where(leases.c.id == item.id).values(released_at=now, release_reason=SESSION_RELEASE_REASON)
        )
        attempt = conn.execute(
            update(job_attempts)
            .where(job_attempts.c.id == item.job_attempt_id, job_attempts.c.status.in_(OPEN_ATTEMPT_STATUSES))
            .values(status="released", ended_at=now, end_reason=SESSION_RELEASE_REASON)
            .returning(job_attempts.c.job_id)
        ).first()
        if attempt is not None:
            conn.execute(update(jobs).where(jobs.c.id == attempt.job_id).values(status="queued"))
        conn.execute(
            insert(platform_events).values(
                project_id=project_id,
                event_type="request.released",
                request_id=item.request_id,
                agent_session_id=item.agent_session_id,
                job_attempt_id=item.job_attempt_id,
                actor_type="user",
                actor_id=actor_login[:128],
                payload={"reason": SESSION_RELEASE_REASON},
            )
        )
    return len(open_leases)


def record_refusal(conn: Connection, *, project_id: uuid.UUID, agent_name: str, reason: str) -> None:
    """Audit a refused registration. Call it in its own transaction. The code itself is never written."""
    audit_record(
        conn,
        project_id=project_id,
        actor_type="agent",
        actor_id=agent_name,
        action="agent.registration_refused",
        outcome="denied",
        target_type="project",
        target_id=str(project_id),
        detail={"reason": reason},
    )
