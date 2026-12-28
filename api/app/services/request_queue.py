"""The request queue: what the MCP tools may do (T-2.1 to T-2.4, T-2.7, T2-01 to T2-03, T2-05).

Every rule the agent depends on lives here, not in the tool functions:
- scope: an agent sees and acts only on requests of its allowed projects (T2-05). A request
  outside scope and an unknown id give the same message, so ids cannot be probed.
- lease: a claim gives a token shown once; only the digest is stored (T2-01, T2-03).
- expiry: a claimed request whose lease has expired goes back to Pending and its clone is removed (T2-02, T-2.4).
- transitions: only the allowed state changes; the agent may set only Pending or Failed by itself.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.domain.leases import LeaseError, acquire, is_expired_claim, require_active
from app.domain.request_state import CLAIMABLE, RequestState, transition
from app.services.workspace import Workspaces
from app.store.requests import RequestRecord, RequestStore, StoreConflict

NOT_IN_SCOPE = "Request not found or not in this agent's projects."
HOLDER_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
AGENT_TARGET_STATES: frozenset[RequestState] = frozenset({RequestState.PENDING, RequestState.FAILED})


class ScopeError(PermissionError):
    """Refusal for a request outside the agent's projects. Same text as an unknown id."""


class RequestQueue:
    def __init__(
        self,
        store: RequestStore,
        workspaces: Workspaces,
        allowed_projects: frozenset[str],
        lease_ttl: timedelta,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._store = store
        self._workspaces = workspaces
        self._projects = allowed_projects
        self._ttl = lease_ttl
        self._clock = clock

    # --- reads -------------------------------------------------------------

    def list_pending(self) -> list[RequestRecord]:
        now = self._clock()
        found: list[RequestRecord] = []
        for record in self._store.list_all():
            if record.project_id not in self._projects:
                continue
            record = self._sweep(record, now)
            if record.state in CLAIMABLE:
                found.append(record)
        return found

    def get_configuration(self, request_id: str, token: str) -> RequestRecord:
        now = self._clock()
        record = self._sweep(self._scoped(request_id), now)
        require_active(record.lease, token, now)
        return record

    # --- writes ------------------------------------------------------------

    def claim(self, request_id: str, holder: str) -> tuple[RequestRecord, str]:
        if not HOLDER_PATTERN.fullmatch(holder):
            raise ValueError("holder must be 1 to 64 letters, digits, dots, dashes or underscores.")
        now = self._clock()
        record = self._sweep(self._scoped(request_id), now)
        lease, token = acquire(record.id, record.state, record.lease, holder, now, self._ttl)
        # The store commits the lease first (compare and set on the version). Only the claim that won
        # the commit creates a clone, so a losing claim never touches the winner's folder.
        pending = record.with_changes(state=transition(record.state, RequestState.CLAIMED), lease=lease)
        try:
            saved = self._store.put(pending)
        except StoreConflict as exc:
            raise LeaseError("Request was changed by another claim. Claim it again.") from exc
        try:
            folder = self._workspaces.create(record.id)
        except Exception:
            # Compensate: the lease is released and the request goes back to Pending; the clone is absent.
            self._store.put(saved.with_changes(state=RequestState.PENDING, lease=None, workspace=None))
            raise
        final = self._store.put(saved.with_changes(workspace=folder))
        return final, token

    def submit_code_diff(self, request_id: str, token: str) -> RequestRecord:
        now = self._clock()
        record = self._sweep(self._scoped(request_id), now)
        require_active(record.lease, token, now)
        next_state = transition(record.state, RequestState.CODE_READY)
        files, patch = self._workspaces.collect_diff(record.id)
        diff_ref = self._workspaces.save_diff(record.id, patch)
        diff_sha = hashlib.sha256(patch.encode("utf-8")).hexdigest()
        updated = record.with_changes(state=next_state, diff_ref=diff_ref, changed_files=files, diff_sha256=diff_sha)
        return self._store.put(updated)

    def update_status(self, request_id: str, token: str, target: RequestState) -> RequestRecord:
        if target not in AGENT_TARGET_STATES:
            raise ValueError("The agent may set only Pending or Failed. Other states are set by the platform.")
        now = self._clock()
        record = self._sweep(self._scoped(request_id), now)
        require_active(record.lease, token, now)
        next_state = transition(record.state, target)
        self._workspaces.remove(record.id)  # released or failed: the clone is never kept (T-2.4)
        updated = record.with_changes(state=next_state, lease=None, workspace=None)
        return self._store.put(updated)

    # --- internals ---------------------------------------------------------

    def _scoped(self, request_id: str) -> RequestRecord:
        record = self._store.get(request_id)
        if record is None or record.project_id not in self._projects:
            raise ScopeError(NOT_IN_SCOPE)
        return record

    def sweep_all(self) -> int:
        """Background and startup recovery (B.6): every claim whose lease has run out goes back to Pending.

        Runs without any agent call, so an idle or disconnected agent cannot hold a request forever.
        Returns the number of requests recovered.
        """
        now = self._clock()
        recovered = 0
        for record in self._store.list_all():
            if is_expired_claim(record.state, record.lease, now):
                self._sweep(record, now)
                recovered += 1
        return recovered

    def _sweep(self, record: RequestRecord, now: datetime) -> RequestRecord:
        """A claim whose lease has run out goes back to Pending and its clone is removed (T2-02)."""
        if not is_expired_claim(record.state, record.lease, now):
            return record
        self._workspaces.remove(record.id)
        released = record.with_changes(state=RequestState.PENDING, lease=None, workspace=None)
        return self._store.put(released)
