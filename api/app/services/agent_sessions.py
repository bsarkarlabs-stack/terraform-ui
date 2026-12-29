"""Stage E: enrollment codes, agent session credentials, revocation and lease renewal (phase 02e: E.1, E.12, E.16).

Rules, all checked here in the database on every call:
- A project admin creates an enrollment code. It is single use, bound to one project and valid for 24 hours.
  Only its SHA-256 digest is stored; the plain code is shown once.
- Registration consumes the code and opens an agent session with a credential. The credential is shown once.
  Only its digest is stored, and the session expires after SBE_AGENT_SESSION_HOURS.
- A session works only for its own project, and only until it expires or an admin revokes it. Revocation closes
  the session and releases its leases, so the request returns to Pending on the next recovery pass.
- A lease is renewed only with its own token, its current fencing epoch, and a session of the agent that holds it.
  Renewal extends the lease by the lease TTL but never past the maximum total duration (SBE_LEASE_MAX_HOURS)
  counted from the claim. A heartbeat never extends a lease.

Refusals use fixed messages. A credential or code of another project gets the same message as an unknown one,
so a caller cannot probe other projects.
"""

from __future__ import annotations

import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Connection, select, update
from sqlalchemy import insert as sa_insert

from app.db.schema import agent_enrollments, agent_sessions, leases, requests
from app.domain.leases import digest
from app.services.requests_db import ensure_agent

ENROLLMENT_TTL = timedelta(hours=24)
REVOKED_BY_ADMIN = "admin_revoked"
SESSION_RELEASE_REASON = "session_revoked"

REFUSED_ENROLLMENT = "Enrollment code is not valid for this project."
REFUSED_CREDENTIAL = "Session credential is not valid for this project."
REFUSED_NO_LEASE = "No active lease for this request."
REFUSED_STALE_EPOCH = "Fencing epoch is stale. The request was claimed again."
REFUSED_LEASE_PROOF = "Lease token does not match this request."
REFUSED_OTHER_AGENT = "This lease belongs to another agent."
REFUSED_LEASE_EXPIRED = "Lease has expired. Claim the request again."
REFUSED_CAP = "Lease has reached its maximum duration. It will expire and the request returns to Pending."


class AgentAuthError(PermissionError):
    """A refused enrollment, session or renewal. The message is fixed and safe to show to the agent."""


@dataclass(frozen=True)
class RegisteredSession:
    session_id: uuid.UUID
    agent_id: uuid.UUID
    agent_name: str
    expires_at: datetime
    credential: str  # shown once; only its digest is stored


@dataclass(frozen=True)
class VerifiedSession:
    session_id: uuid.UUID
    project_id: uuid.UUID
    agent_id: uuid.UUID


@dataclass(frozen=True)
class RenewedLease:
    request_id: uuid.UUID
    expires_at: datetime


def _new_secret(nbytes: int) -> str:
    return secrets.token_urlsafe(nbytes)


def create_enrollment_code(
    conn: Connection, project_id: uuid.UUID, created_by_user_id: uuid.UUID, now: datetime
) -> tuple[str, datetime]:
    """Admin action. Returns the plain code (show once) and its expiry. Only the digest is stored.

    The creator is required: agent_enrollments.created_by_user_id is NOT NULL (revision 0005_stage_e_cursor).
    """
    code = _new_secret(24)
    expires_at = now + ENROLLMENT_TTL
    conn.execute(
        sa_insert(agent_enrollments).values(
            project_id=project_id,
            code_digest=digest(code),
            expires_at=expires_at,
            created_by_user_id=created_by_user_id,
        )
    )
    return code, expires_at


def register_agent(
    conn: Connection,
    project_id: uuid.UUID,
    enrollment_code: str,
    agent_name: str,
    now: datetime,
    session_ttl: timedelta,
) -> RegisteredSession:
    """Consume one enrollment code and open an agent session. The code works once, for its project only.

    The code row is locked with FOR UPDATE and checked (unused, unexpired, this project) before any row is written. A
    concurrent registration with the same code waits on the lock and then finds used_at set, so it is refused.
    The code is marked used with used_by_agent_session_id in the same transaction, because the schema requires the
    two to be set together and to name a session of the same project. A refusal raises AgentAuthError before the
    session row is inserted.
    """
    code_id = conn.execute(
        select(agent_enrollments.c.id)
        .where(
            agent_enrollments.c.code_digest == digest(enrollment_code),
            agent_enrollments.c.project_id == project_id,
            agent_enrollments.c.used_at.is_(None),
            agent_enrollments.c.expires_at > now,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if code_id is None:
        raise AgentAuthError(REFUSED_ENROLLMENT)
    agent_id = ensure_agent(conn, project_id, agent_name)
    credential = _new_secret(32)
    expires_at = now + session_ttl
    session_id = conn.execute(
        sa_insert(agent_sessions)
        .values(
            project_id=project_id,
            agent_id=agent_id,
            execution_mode="manual_ide",
            status="active",
            last_heartbeat_at=now,
            credential_digest=digest(credential),
            expires_at=expires_at,
        )
        .returning(agent_sessions.c.id)
    ).scalar_one()
    marked = conn.execute(
        update(agent_enrollments)
        .where(agent_enrollments.c.id == code_id, agent_enrollments.c.used_at.is_(None))
        .values(used_at=now, used_by_agent_session_id=session_id)
        .returning(agent_enrollments.c.id)
    ).first()
    if marked is None:  # cannot happen while the row lock is held; refused rather than assumed
        raise AgentAuthError(REFUSED_ENROLLMENT)
    return RegisteredSession(
        session_id=session_id,
        agent_id=agent_id,
        agent_name=agent_name,
        expires_at=expires_at,
        credential=credential,
    )


def verify_session(conn: Connection, project_id: uuid.UUID, credential: str, now: datetime) -> VerifiedSession:
    """The session check. A credential of another project is refused with the same message as an unknown one."""
    row = conn.execute(
        select(
            agent_sessions.c.id,
            agent_sessions.c.project_id,
            agent_sessions.c.agent_id,
            agent_sessions.c.status,
            agent_sessions.c.expires_at,
        ).where(agent_sessions.c.credential_digest == digest(credential))
    ).first()
    if row is None or row.project_id != project_id:
        raise AgentAuthError(REFUSED_CREDENTIAL)
    if row.status == "closed":
        raise AgentAuthError("Agent session has been revoked.")
    if row.expires_at <= now:
        raise AgentAuthError("Agent session has expired.")
    return VerifiedSession(session_id=row.id, project_id=row.project_id, agent_id=row.agent_id)


def revoke_session(conn: Connection, project_id: uuid.UUID, session_id: uuid.UUID, now: datetime) -> int:
    """Admin action. Closes the session and releases the open leases of its agent. Returns how many were released.

    A claim opens its own session row (Stage B), so a lease is held by a claim session, not by the credential session.
    The lease proof is per agent (renew_lease checks the same agent), so the release is by agent: every open lease of
    the agent in this project ends with the revocation, whichever session opened it.
    """
    closed = conn.execute(
        update(agent_sessions)
        .where(
            agent_sessions.c.id == session_id,
            agent_sessions.c.project_id == project_id,
            agent_sessions.c.status != "closed",
        )
        .values(status="closed", ended_at=now, revoked_at=now, revoked_reason=REVOKED_BY_ADMIN)
        .returning(agent_sessions.c.agent_id)
    ).first()
    if closed is None:
        return 0
    agent_sessions_of_agent = select(agent_sessions.c.id).where(
        agent_sessions.c.agent_id == closed.agent_id, agent_sessions.c.project_id == project_id
    )
    released = conn.execute(
        update(leases)
        .where(leases.c.agent_session_id.in_(agent_sessions_of_agent), leases.c.released_at.is_(None))
        .values(released_at=now, release_reason=SESSION_RELEASE_REASON)
    )
    return int(released.rowcount or 0)


def renew_lease(
    conn: Connection,
    *,
    session_credential: str,
    request_code: str,
    lease_token: str,
    fencing_epoch: int,
    now: datetime,
    lease_ttl: timedelta,
    lease_max: timedelta,
) -> RenewedLease:
    """Extend one active lease. A heartbeat never does this. Every refusal uses a fixed message.

    Order of checks: the request's project must match the session (cross-project refused), the session is valid,
    the lease is active with the current epoch, the token matches, the holder is the same agent, the lease has not
    expired, and the total duration has not reached the cap. Only then is expires_at moved forward, and never past
    claimed_at + lease_max.
    """
    row = conn.execute(select(requests.c.id, requests.c.project_id).where(requests.c.code == request_code)).first()
    if row is None:
        raise AgentAuthError(REFUSED_NO_LEASE)
    session = verify_session(conn, row.project_id, session_credential, now)
    lease = conn.execute(
        select(
            leases.c.id,
            leases.c.fencing_epoch,
            leases.c.token_digest,
            leases.c.expires_at,
            leases.c.created_at,
            leases.c.agent_session_id,
        )
        .where(leases.c.request_id == row.id, leases.c.released_at.is_(None))
        .with_for_update()
    ).first()
    if lease is None:
        raise AgentAuthError(REFUSED_NO_LEASE)
    if lease.fencing_epoch != fencing_epoch:
        raise AgentAuthError(REFUSED_STALE_EPOCH)
    if not hmac.compare_digest(lease.token_digest, digest(lease_token)):
        raise AgentAuthError(REFUSED_LEASE_PROOF)
    holder_agent = conn.execute(
        select(agent_sessions.c.agent_id).where(agent_sessions.c.id == lease.agent_session_id)
    ).scalar_one()
    if holder_agent != session.agent_id:
        raise AgentAuthError(REFUSED_OTHER_AGENT)
    cap = lease.created_at + lease_max
    if now >= cap:  # checked first, so a renewal at the cap says why it is refused
        raise AgentAuthError(REFUSED_CAP)
    if lease.expires_at <= now:
        raise AgentAuthError(REFUSED_LEASE_EXPIRED)
    new_expiry = min(now + lease_ttl, cap)
    conn.execute(update(leases).where(leases.c.id == lease.id).values(expires_at=new_expiry))
    return RenewedLease(request_id=row.id, expires_at=new_expiry)


def describe_session(conn: Connection, session_id: uuid.UUID) -> dict[str, Any]:
    """Non-secret view of one session for tests and admin screens. Never the credential or its digest."""
    row = conn.execute(
        select(
            agent_sessions.c.status,
            agent_sessions.c.revoked_reason,
            agent_sessions.c.expires_at,
        ).where(agent_sessions.c.id == session_id)
    ).one()
    return {"status": row.status, "revoked_reason": row.revoked_reason, "expires_at": row.expires_at}
