"""PostgreSQL implementation of RequestStore (B.4, B.5, B.6, B.8).

The queue rules stay in app/services/request_queue.py. This store only keeps the state durable and atomic:

- put() runs in one transaction. It locks the request row (SELECT ... FOR UPDATE), checks the version the
  caller read (compare and set, StoreConflict on a mismatch), then writes the change.
- Every state change writes its audit row in that same transaction (B.8): claim, release, expiry, failure and
  diff submission. If any write fails, the change and its audit row are rolled back together.
- A new lease writes the agent session, the job (reused while open), the attempt, the lease (digest only),
  the history event, the platform event and the fencing epoch. The lease token is never stored.
- A released or expired lease closes the attempt and the lease. An expired lease that goes back to Pending is
  recorded as a retry. A Failed request closes the job, and an attempt that a live failure ended is `failed`.
- A diff writes a code_revisions row (sequence, changed files, SHA-256; the patch stays on disk).
- Progress events and heartbeats are written only for the active claim. A heartbeat never extends the lease.
- get() and list_all() rebuild the RequestRecord from the rows, so a restart loses nothing.
"""

from __future__ import annotations

import hmac
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Connection, Engine, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db.schema import (
    agent_sessions,
    agents,
    code_revisions,
    job_attempts,
    jobs,
    leases,
    platform_events,
    projects,
    request_events,
    requests,
    targets,
)
from app.domain.leases import Lease, LeaseError
from app.domain.request_state import RequestState
from app.services.audit import record as audit_record
from app.store.requests import RequestRecord, StoreConflict

ACTIVE_JOB = ("queued", "running")


def _is_submission(record: RequestRecord) -> bool:
    """A coding submit: the request moves to CodeReady with a persisted patch while its lease is still held."""
    return (
        record.state == RequestState.CODE_READY
        and record.lease is not None
        and record.diff_sha256 is not None
        and record.diff_ref is not None
    )


def _session_is_live(status: str, expires_at: datetime, now: datetime) -> bool:
    """E.12: a session is live when it is not closed (revoked or ended) and has not reached its expiry.
    A lost session (no heartbeat) stays live: its next heartbeat revives it, as before."""
    return status != "closed" and now < expires_at


class PostgresRequestStore:
    def __init__(
        self,
        engine: Engine,
        clock: Callable[[], datetime] | None = None,
        session_ttl: timedelta = timedelta(hours=12),
    ) -> None:
        # The same clock as the queue decides whether a lease has expired, so both always agree.
        self._engine = engine
        self._clock = clock or (lambda: datetime.now(UTC))
        # E.12: lifetime of an agent session created by a claim (SBE_AGENT_SESSION_HOURS).
        self._session_ttl = session_ttl

    # --- reads -------------------------------------------------------------

    def list_all(self) -> list[RequestRecord]:
        with self._engine.connect() as conn:
            codes = conn.execute(select(requests.c.code).order_by(requests.c.code)).scalars().all()
            return [record for record in (self._load_by_code(conn, code) for code in codes) if record is not None]

    def get(self, request_id: str) -> RequestRecord | None:
        with self._engine.connect() as conn:
            return self._load_by_code(conn, request_id)

    # --- writes ------------------------------------------------------------

    def put(self, record: RequestRecord) -> RequestRecord:
        now = self._clock()
        with self._engine.begin() as conn:
            row = conn.execute(
                select(
                    requests.c.id,
                    requests.c.code,
                    requests.c.project_id,
                    requests.c.state,
                    requests.c.state_version,
                    requests.c.fencing_epoch,
                )
                .where(requests.c.code == record.id)
                .with_for_update()
            ).first()
            if row is None:
                raise LookupError(f"unknown request {record.id}")
            if row.state_version != record.version:
                raise StoreConflict(f"{record.id} changed while it was being updated")

            active = conn.execute(
                select(leases).where(leases.c.request_id == row.id, leases.c.released_at.is_(None)).with_for_update()
            ).first()
            epoch = row.fencing_epoch
            holder = record.lease.holder if record.lease is not None else "platform"

            if _is_submission(record):
                # The submit close is its own path: the lease closes with release reason "submitted", the attempt
                # and job end as succeeded (never queued), in the same transaction as the revision below.
                # A submit without an open lease is a stale agent: refused, nothing is written.
                if active is None:
                    raise LeaseError("No active lease for this request.")
                self._close_submitted(conn, row, active, record, now)
            elif record.lease is not None and active is None:
                epoch = row.fencing_epoch + 1
                self._open_claim(conn, row, record.lease, epoch, now)
                self._audit(conn, row, "request.claim", "agent", record.lease.holder, {"state": "Claimed"})
            elif record.lease is not None and active is not None and active.token_digest != record.lease.token_digest:
                # I02-B: a different lease is already open on this request. A second claim (or a stale record that
                # carries another token) must never be written next to it, so the write is refused and nothing changes.
                raise LeaseError("Request is already claimed by another agent.")
            elif record.lease is None and active is not None and record.state == RequestState.CODE_READY:
                # A CodeReady request never returns to Pending and is never requeued (lifecycle item 5).
                self._close_codeready_lease(conn, row, active, now)
            elif record.lease is None and active is not None:
                expired = active.expires_at <= now
                self._close_claim(conn, row, active, record.state, now)
                if expired:
                    action, actor_type, actor_id = "lease.expire", "system", "platform"
                elif record.state == RequestState.FAILED:
                    action, actor_type, actor_id = "request.fail", "agent", "agent"
                else:
                    action, actor_type, actor_id = "request.release", "agent", "agent"
                # BUG-E20-F: the reason names what ended the lease: the expiry, the agent's failure or its release.
                reason = "expired" if expired else ("failed" if record.state == RequestState.FAILED else "released")
                self._audit(conn, row, action, actor_type, actor_id, {"state": record.state.value, "reason": reason})

            if record.diff_sha256 is not None and record.diff_ref is not None:
                sequence = self._record_revision(conn, row, record, active, now)
                if sequence is not None:
                    self._audit(conn, row, "request.submit", "agent", holder, {"count": sequence})

            new_state = record.state.value
            if new_state != row.state:
                conn.execute(
                    insert(request_events).values(
                        project_id=row.project_id,
                        request_id=row.id,
                        from_state=row.state,
                        to_state=new_state,
                        actor_type="agent" if record.lease is not None else "system",
                        actor_id=holder[:128],
                        execution_mode="manual_ide",
                        reason=None,
                    )
                )
            conn.execute(
                update(requests)
                .where(requests.c.id == row.id)
                .values(
                    state=new_state,
                    state_version=requests.c.state_version + 1,
                    fencing_epoch=epoch,
                    updated_at=now,
                )
            )
            saved = self._load_by_id(conn, row.id)
        return saved

    def append_event(
        self, request_id: str, event_type: str, actor_id: str, payload: dict[str, Any], token_digest: str
    ) -> None:
        """Progress and similar events. Not a state change, so no audit row; linked to the active attempt.
        Fenced (B1): the lease token digest is checked in the same transaction as the insert."""
        now = self._clock()
        with self._engine.begin() as conn:
            row, active = self._fenced_lease(conn, request_id, token_digest, now)
            conn.execute(
                insert(platform_events).values(
                    project_id=row.project_id,
                    event_type=event_type,
                    request_id=row.id,
                    agent_session_id=active.agent_session_id if active is not None else None,
                    job_attempt_id=active.job_attempt_id if active is not None else None,
                    actor_type="agent",
                    actor_id=actor_id[:128],
                    payload=payload,
                )
            )
            self._beat(conn, active, now)

    def touch_session(self, request_id: str, token_digest: str) -> None:
        """Heartbeat for the active claim. Fenced (B1): a stale token is refused and touches nothing."""
        now = self._clock()
        with self._engine.begin() as conn:
            _, active = self._fenced_lease(conn, request_id, token_digest, now)
            self._beat(conn, active, now)

    @contextmanager
    def lock_request(self, request_id: str) -> Iterator[None]:
        """B3 cross-process: hold the request row lock for the block. put() takes the same row lock to commit a
        claim's lease, so a claim in another process waits until the block ends."""
        with self._engine.begin() as conn:
            conn.execute(select(requests.c.id).where(requests.c.code == request_id).with_for_update())
            yield

    def remove_clone_if_unclaimed(self, request_id: str, remove: Callable[[], None]) -> bool:
        """I02-B ownership check before a clone is deleted. Under the request row lock, remove() runs only when no lease
        is open on the request. A claim in another process takes the same row lock, so it waits until the removal ends
        and then creates its own clone. Returns True when remove() ran, False when a live claim owns the clone."""
        with self._engine.begin() as conn:
            row = conn.execute(select(requests.c.id).where(requests.c.code == request_id).with_for_update()).first()
            if row is None:
                raise LookupError(f"unknown request {request_id}")
            open_lease = conn.execute(
                select(leases.c.id).where(leases.c.request_id == row.id, leases.c.released_at.is_(None))
            ).first()
            if open_lease is not None:
                return False
            remove()
            return True

    def mark_lost_sessions(self, cutoff: datetime) -> int:
        """Sessions that hold an active claim and have not sent a heartbeat since cutoff are marked lost.
        The claim itself is not released here: only the lease expiry does that (B.6)."""
        with self._engine.begin() as conn:
            found = conn.execute(
                select(
                    agent_sessions.c.id,
                    agent_sessions.c.project_id,
                    leases.c.request_id,
                    leases.c.job_attempt_id,
                )
                .join(leases, leases.c.agent_session_id == agent_sessions.c.id)
                .where(
                    agent_sessions.c.status == "active",
                    agent_sessions.c.last_heartbeat_at < cutoff,
                    leases.c.released_at.is_(None),
                )
                .with_for_update(of=agent_sessions)
            ).all()
            for item in found:
                conn.execute(update(agent_sessions).where(agent_sessions.c.id == item.id).values(status="lost"))
                conn.execute(
                    insert(platform_events).values(
                        project_id=item.project_id,
                        event_type="agent.lost",
                        request_id=item.request_id,
                        agent_session_id=item.id,
                        job_attempt_id=item.job_attempt_id,
                        actor_type="system",
                        actor_id="platform",
                        payload={},
                    )
                )
                # B12: the status change is audited in the same transaction as the change itself (B.8).
                audit_record(
                    conn,
                    project_id=item.project_id,
                    actor_type="system",
                    actor_id="platform",
                    action="agent.lost",
                    outcome="allowed",
                    target_type="agent_session",
                    target_id=str(item.id),
                    request_id=item.request_id,
                    detail={"state": "lost"},
                )
            return len(found)

    def agent_revoked(self, project_slug: str, holder: str) -> bool:
        """M1: an agent is revoked when it has closed sessions in the project and none that is open. A claim of a
        revoked agent is refused. Re-enrolling the agent opens a new session, which lifts the refusal."""
        with self._engine.connect() as conn:
            statuses = (
                conn.execute(
                    select(agent_sessions.c.status)
                    .join(agents, agents.c.id == agent_sessions.c.agent_id)
                    .join(projects, projects.c.id == agent_sessions.c.project_id)
                    .where(projects.c.slug == project_slug, agents.c.name == holder)
                )
                .scalars()
                .all()
            )
        return bool(statuses) and all(status == "closed" for status in statuses)

    # --- internals ---------------------------------------------------------

    def _fenced_lease(self, conn: Connection, request_id: str, token_digest: str, now: datetime) -> tuple[Any, Any]:
        """B1: the active lease of the request, only when token_digest is its digest and it has not expired.

        The request row is locked first, in the same order put() uses, so a concurrent claim cannot commit a new lease
        between this check and the caller's write. The caller writes in the same transaction. Raises LeaseError when
        the token is not the active one (a stale agent), so nothing is written for it."""
        row = conn.execute(
            select(requests.c.id, requests.c.code, requests.c.project_id)
            .where(requests.c.code == request_id)
            .with_for_update()
        ).first()
        if row is None:
            raise LookupError(f"unknown request {request_id}")
        active = conn.execute(
            select(
                leases.c.id,
                leases.c.agent_session_id,
                leases.c.job_attempt_id,
                leases.c.token_digest,
                leases.c.expires_at,
            )
            .where(leases.c.request_id == row.id, leases.c.released_at.is_(None))
            .with_for_update()
        ).first()
        if active is None or not hmac.compare_digest(active.token_digest, token_digest):
            raise LeaseError("Lease token does not match this request.")
        if active.expires_at <= now:
            raise LeaseError("Lease has expired. Claim the request again.")
        return row, active

    def _beat(self, conn: Connection, active: Any, now: datetime) -> None:
        if active is None:
            return
        # A closed session (revoked or ended) is never revived. The refusal raises inside the caller's transaction, so
        # the caller's write (for example a progress event) is rolled back with it. A lost session is revived as before.
        beat = conn.execute(
            update(agent_sessions)
            .where(agent_sessions.c.id == active.agent_session_id, agent_sessions.c.status != "closed")
            .values(last_heartbeat_at=now, status="active")
        )
        if (beat.rowcount or 0) == 0:
            raise LeaseError("Agent session has been revoked.")
        conn.execute(update(job_attempts).where(job_attempts.c.id == active.job_attempt_id).values(heartbeat_at=now))

    def _audit(
        self, conn: Connection, row: Any, action: str, actor_type: str, actor_id: str, detail: dict[str, Any]
    ) -> None:
        audit_record(
            conn,
            project_id=row.project_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            outcome="allowed",
            target_type="request",
            target_id=row.code,
            request_id=row.id,
            detail=detail,
        )

    def _open_claim(self, conn: Connection, row: Any, lease: Lease, epoch: int, now: datetime) -> None:
        project_id = row.project_id
        agent_id = conn.execute(
            pg_insert(agents)
            .values(project_id=project_id, name=lease.holder, principal_ref="mcp-claim")
            .on_conflict_do_nothing(index_elements=["project_id", "name"])
            .returning(agents.c.id)
        ).scalar_one_or_none()
        if agent_id is None:
            agent_id = conn.execute(
                select(agents.c.id).where(agents.c.project_id == project_id, agents.c.name == lease.holder)
            ).scalar_one()
        session_id = conn.execute(
            insert(agent_sessions)
            .values(
                project_id=project_id,
                agent_id=agent_id,
                execution_mode="manual_ide",
                status="active",
                source=lease.source,
                last_heartbeat_at=now,
                expires_at=now + self._session_ttl,
            )
            .returning(agent_sessions.c.id)
        ).scalar_one()

        job_id = conn.execute(
            select(jobs.c.id).where(jobs.c.request_id == row.id, jobs.c.status.in_(ACTIVE_JOB))
        ).scalar_one_or_none()
        if job_id is None:
            job_id = conn.execute(
                insert(jobs)
                .values(project_id=project_id, request_id=row.id, execution_mode="manual_ide", status="queued")
                .returning(jobs.c.id)
            ).scalar_one()
        attempt_no = (
            conn.execute(
                select(func.coalesce(func.max(job_attempts.c.attempt_no), 0)).where(job_attempts.c.job_id == job_id)
            ).scalar_one()
            + 1
        )
        attempt_id = conn.execute(
            insert(job_attempts)
            .values(
                project_id=project_id,
                job_id=job_id,
                request_id=row.id,
                attempt_no=attempt_no,
                agent_session_id=session_id,
                lease_epoch=epoch,
                status="claimed",
            )
            .returning(job_attempts.c.id)
        ).scalar_one()
        conn.execute(update(jobs).where(jobs.c.id == job_id).values(status="running"))
        conn.execute(
            insert(leases).values(
                project_id=project_id,
                job_attempt_id=attempt_id,
                request_id=row.id,
                agent_session_id=session_id,
                fencing_epoch=epoch,
                token_digest=lease.token_digest,
                expires_at=lease.expires_at,
            )
        )
        for event_type in ("request.claimed", "attempt.started"):
            conn.execute(
                insert(platform_events).values(
                    project_id=project_id,
                    event_type=event_type,
                    request_id=row.id,
                    agent_session_id=session_id,
                    job_attempt_id=attempt_id,
                    actor_type="agent",
                    actor_id=lease.holder[:128],
                    payload={"epoch": epoch, "attempt": attempt_no},
                )
            )

    def _close_claim(self, conn: Connection, row: Any, active: Any, new_state: RequestState, now: datetime) -> None:
        # BUG-E20-F (architecture 17.5): expiry ends the attempt, also when the request then becomes Failed. A
        # failure of a live claim ends the attempt as failed; a release ends it as released.
        expired = active.expires_at <= now
        failed = not expired and new_state == RequestState.FAILED
        reason = "expired" if expired else ("failed" if failed else "released")
        conn.execute(update(leases).where(leases.c.id == active.id).values(released_at=now, release_reason=reason))
        conn.execute(
            update(job_attempts)
            .where(job_attempts.c.id == active.job_attempt_id)
            .values(
                status=reason,
                ended_at=now,
                end_reason=reason,
            )
        )
        job_id = conn.execute(
            select(job_attempts.c.job_id).where(job_attempts.c.id == active.job_attempt_id)
        ).scalar_one()
        if new_state == RequestState.FAILED:
            conn.execute(update(jobs).where(jobs.c.id == job_id).values(status="failed", finished_at=now))
        else:
            conn.execute(update(jobs).where(jobs.c.id == job_id).values(status="queued"))
        conn.execute(
            insert(platform_events).values(
                project_id=row.project_id,
                event_type="lease.expired" if expired else ("request.failed" if failed else "request.released"),
                request_id=row.id,
                agent_session_id=active.agent_session_id,
                job_attempt_id=active.job_attempt_id,
                actor_type="system" if expired else "agent",
                actor_id="platform" if expired else "agent",
                payload={"reason": reason},
            )
        )
        if expired and new_state == RequestState.PENDING:
            conn.execute(
                insert(platform_events).values(
                    project_id=row.project_id,
                    event_type="request.retry_queued",
                    request_id=row.id,
                    actor_type="system",
                    actor_id="platform",
                    payload={},
                )
            )

    def _close_codeready_lease(self, conn: Connection, row: Any, active: Any, now: datetime) -> None:
        """Close an open lease that ran out on a CodeReady request (for example a lease left open before submit
        closed leases). The diff is already persisted, so the attempt and job end as succeeded and nothing is
        requeued. The request state and its revisions are not touched."""
        expired = active.expires_at <= now
        reason = "expired" if expired else "released"
        conn.execute(update(leases).where(leases.c.id == active.id).values(released_at=now, release_reason=reason))
        conn.execute(
            update(job_attempts)
            .where(job_attempts.c.id == active.job_attempt_id)
            .values(status="succeeded", ended_at=now, end_reason=reason)
        )
        job_id = conn.execute(
            select(job_attempts.c.job_id).where(job_attempts.c.id == active.job_attempt_id)
        ).scalar_one()
        conn.execute(update(jobs).where(jobs.c.id == job_id).values(status="succeeded", finished_at=now))
        conn.execute(
            insert(platform_events).values(
                project_id=row.project_id,
                event_type="lease.expired" if expired else "attempt.finished",
                request_id=row.id,
                agent_session_id=active.agent_session_id,
                job_attempt_id=active.job_attempt_id,
                actor_type="system",
                actor_id="platform",
                payload={"reason": reason, "state": RequestState.CODE_READY.value},
            )
        )
        action = "lease.expire" if expired else "lease.release"
        self._audit(conn, row, action, "system", "platform", {"state": RequestState.CODE_READY.value, "reason": reason})

    def _close_submitted(self, conn: Connection, row: Any, active: Any, record: RequestRecord, now: datetime) -> None:
        """Close the coding lease after a successful submit. Coding success is not deployment success:
        the job and attempt end as succeeded, nothing is requeued, and no deployment field is set."""
        if record.lease is None or active.token_digest != record.lease.token_digest:
            raise LeaseError("Lease token does not match this request.")
        conn.execute(update(leases).where(leases.c.id == active.id).values(released_at=now, release_reason="submitted"))
        conn.execute(
            update(job_attempts)
            .where(job_attempts.c.id == active.job_attempt_id)
            .values(status="succeeded", ended_at=now, end_reason="submitted")
        )
        job_id = conn.execute(
            select(job_attempts.c.job_id).where(job_attempts.c.id == active.job_attempt_id)
        ).scalar_one()
        conn.execute(update(jobs).where(jobs.c.id == job_id).values(status="succeeded", finished_at=now))
        conn.execute(
            insert(platform_events).values(
                project_id=row.project_id,
                event_type="attempt.finished",
                request_id=row.id,
                agent_session_id=active.agent_session_id,
                job_attempt_id=active.job_attempt_id,
                actor_type="agent",
                actor_id=record.lease.holder[:128],
                payload={"reason": "submitted"},
            )
        )
        self._audit(conn, row, "lease.release", "agent", record.lease.holder, {"reason": "submitted"})

    def _record_revision(
        self, conn: Connection, row: Any, record: RequestRecord, active: Any, now: datetime
    ) -> int | None:
        """Write a code revision for a new patch. Returns its sequence, or None when the patch is unchanged."""
        existing = conn.execute(
            select(code_revisions.c.diff_sha256)
            .where(code_revisions.c.request_id == row.id)
            .order_by(code_revisions.c.sequence.desc())
        ).first()
        if existing is not None and existing.diff_sha256 == record.diff_sha256:
            return None  # the same patch again: no new revision
        sequence = (
            conn.execute(
                select(func.coalesce(func.max(code_revisions.c.sequence), 0)).where(
                    code_revisions.c.request_id == row.id
                )
            ).scalar_one()
            + 1
        )
        attempt_id = (
            active.job_attempt_id
            if active is not None
            else conn.execute(
                select(job_attempts.c.id)
                .where(job_attempts.c.request_id == row.id)
                .order_by(job_attempts.c.attempt_no.desc())
            ).scalar()
        )
        conn.execute(
            insert(code_revisions).values(
                project_id=row.project_id,
                request_id=row.id,
                job_attempt_id=attempt_id,
                sequence=sequence,
                changed_files=list(record.changed_files),
                diff_path=record.diff_ref,
                diff_sha256=record.diff_sha256,
                validation_status="not_run",
            )
        )
        conn.execute(
            insert(platform_events).values(
                project_id=row.project_id,
                event_type="request.diff_submitted",
                request_id=row.id,
                job_attempt_id=attempt_id,
                actor_type="agent",
                actor_id=(record.lease.holder if record.lease is not None else "agent")[:128],
                payload={"sequence": sequence, "files": len(record.changed_files)},
            )
        )
        return int(sequence)

    def _load_by_code(self, conn: Connection, code: str) -> RequestRecord | None:
        row_id = conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one_or_none()
        if row_id is None:
            return None
        return self._load_by_id(conn, row_id)

    def _load_by_id(self, conn: Connection, request_id: uuid.UUID) -> RequestRecord:
        row = conn.execute(
            select(
                requests.c.id,
                requests.c.code,
                requests.c.state,
                requests.c.state_version,
                requests.c.configuration,
                requests.c.summary,
                projects.c.slug.label("project_slug"),
                targets.c.key.label("target_key"),
            )
            .join(projects, projects.c.id == requests.c.project_id)
            .join(targets, targets.c.id == requests.c.target_id)
            .where(requests.c.id == request_id)
        ).one()
        lease_row = conn.execute(
            select(
                leases,
                agents.c.name.label("holder"),
                agent_sessions.c.status.label("session_status"),
                agent_sessions.c.expires_at.label("session_expires_at"),
            )
            .join(agent_sessions, agent_sessions.c.id == leases.c.agent_session_id)
            .join(agents, agents.c.id == agent_sessions.c.agent_id)
            .where(leases.c.request_id == request_id, leases.c.released_at.is_(None))
        ).first()
        lease = (
            Lease(
                request_id=row.code,
                holder=lease_row.holder,
                token_digest=lease_row.token_digest,
                expires_at=lease_row.expires_at,
                # E.12: a revoked session, or one past its expiry, cannot use its lease (refused on every lease tool).
                session_live=_session_is_live(lease_row.session_status, lease_row.session_expires_at, self._clock()),
            )
            if lease_row is not None
            else None
        )
        state = RequestState(row.state)
        revision = conn.execute(
            select(code_revisions)
            .where(code_revisions.c.request_id == request_id)
            .order_by(code_revisions.c.sequence.desc())
            .limit(1)
        ).first()
        attempts = conn.execute(
            select(func.count()).select_from(job_attempts).where(job_attempts.c.request_id == request_id)
        ).scalar_one()
        return RequestRecord(
            id=row.code,
            project_id=row.project_slug,
            target_id=row.target_key,
            summary=row.summary,
            state=state,
            configuration={key: str(value) for key, value in dict(row.configuration).items()},
            lease=lease,
            workspace=row.code if lease is not None and state == RequestState.CLAIMED else None,
            diff_ref=revision.diff_path if revision is not None else None,
            changed_files=tuple(revision.changed_files) if revision is not None else (),
            diff_sha256=revision.diff_sha256 if revision is not None else None,
            version=row.state_version,
            attempts=int(attempts),
        )
