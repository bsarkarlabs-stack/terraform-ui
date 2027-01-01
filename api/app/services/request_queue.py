"""The request queue: what the MCP tools may do (T-2.1 to T-2.4, T-2.7, T2-01 to T2-03, T2-05, B.5, B.6).

Every rule the agent depends on lives here, not in the tool functions:
- scope: an agent sees and acts only on requests of its allowed projects (T2-05). A request
  outside scope and an unknown id give the same message, so ids cannot be probed.
- lease: a claim gives a token shown once; only the digest is stored (T2-01, T2-03). Every action
  after the claim needs the token of the current lease, so a stale agent cannot submit (fencing).
- expiry: a claimed request whose lease has expired goes back to Pending and its clone is removed (T2-02, T-2.4).
- retries: a request may be claimed at most max_attempts times. An expiry after the last attempt makes it Failed.
- validation: a submit runs the pre-init checks at once (E.17). A failed check keeps the claim, so the agent corrects
  the change under the same lease. Failed runs share one limit with the full validation run. At the limit the request
  is Failed and the lease is released (F10-2). A submit inside the minimum interval is refused.
- heartbeat: an explicit call from the agent marks it alive. It never extends the lease, and an idle IDE
  sends nothing on its own (owner rule).
- recovery: sweep_all runs at startup and on an interval. It recovers expired claims, marks sessions without
  heartbeat as lost, and removes clones that no active claim owns.
- transitions: only the allowed state changes; the agent may set only Pending or Failed by itself.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

from app.config import ConfigError
from app.domain.agent_source import DEFAULT_SOURCE
from app.domain.branch_naming import REQUEST_CODE_PATTERN, feature_branch_name
from app.domain.leases import Lease, LeaseError, acquire, is_active, is_expired_claim, require_active
from app.domain.request_state import CLAIMABLE, WITHDRAWABLE, RequestState, TransitionError, transition
from app.domain.secret_check import contains_secret
from app.domain.submission_rules import MAX_DIFF_BYTES, diff_too_large, files_outside_stack, stack_parts
from app.domain.validation_retry import (
    RetryLimitReached,
    RetryOutcome,
    SubmittedTooSoon,
    decide_retry,
    retry_after_seconds,
)
from app.integrations.git_trust import canonical_trusted_paths, claim_git_config
from app.services.validation import (
    FAILED,
    GitError,
    MemoryLedger,
    PostgresLedger,
    SubmissionLedger,
    ValidationInput,
    ValidationOutcome,
    build_outcome,
    early_findings,
)
from app.services.workspace import WorkspaceError, Workspaces
from app.store.postgres_requests import PostgresRequestStore
from app.store.requests import RequestRecord, RequestStore, StoreConflict

logger = logging.getLogger("sbe.queue")

NOT_IN_SCOPE = "Request not found or not in this agent's projects."
HOLDER_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
AGENT_TARGET_STATES: frozenset[RequestState] = frozenset({RequestState.PENDING, RequestState.FAILED})
MAX_PROGRESS_CHARS = 200
RETRY_LIMIT_TEXT = "Retry limit reached for this request. An operator must review it before it can be claimed again."
REVOKED_AGENT_TEXT = "This agent was revoked and cannot claim requests. A project administrator must enroll it again."


ACCEPTED: Final = "accepted"  # stored and handed on; not a validation pass
VALIDATION_FAILED: Final = "validation_failed"
MIN_INTERVAL_ENV: Final = "SBE_VALIDATION_MIN_INTERVAL_SECONDS"
MIN_INTERVAL_DEFAULT: Final = 5
MIN_INTERVAL_MAX: Final = 3600


def minimum_interval(environ: Mapping[str, str]) -> timedelta:
    """F10-2: the time between a validation run and the next submission of the same request. 0 disables it."""
    raw = environ.get(MIN_INTERVAL_ENV, "").strip()
    if not raw:
        return timedelta(seconds=MIN_INTERVAL_DEFAULT)
    if not re.fullmatch(r"[0-9]{1,4}", raw) or int(raw) > MIN_INTERVAL_MAX:
        raise ConfigError(f"{MIN_INTERVAL_ENV} must be a whole number of seconds from 0 to {MIN_INTERVAL_MAX}.")
    return timedelta(seconds=int(raw))


@dataclass(frozen=True)
class SubmitResult(RequestRecord):
    """The stored request after a submit. After validation_failed below the limit it still holds its lease."""

    validation_outcome: str = ACCEPTED
    revision_sequence: int = 0
    validation: ValidationOutcome | None = None  # set for validation_failed


def _submit_result(
    record: RequestRecord, outcome: str, sequence: int, validation: ValidationOutcome | None = None
) -> SubmitResult:
    values: dict[str, Any] = {item.name: getattr(record, item.name) for item in fields(RequestRecord)}
    return SubmitResult(**values, validation_outcome=outcome, revision_sequence=sequence, validation=validation)


class ScopeError(PermissionError):
    """Refusal for a request outside the agent's projects. Same text as an unknown id."""


def _lease_must_close(record: RequestRecord, now: datetime) -> bool:
    """True when a lease has run out and must be closed: a claim (back to Pending) or a CodeReady request.

    A CodeReady request never returns to Pending and is never requeued: its diff is persisted, so only the
    lease closes (database.md, request and lease lifecycle, item 5)."""
    if is_expired_claim(record.state, record.lease, now):
        return True
    return record.state == RequestState.CODE_READY and record.lease is not None and not is_active(record.lease, now)


class RequestQueue:
    def __init__(
        self,
        store: RequestStore,
        workspaces: Workspaces,
        allowed_projects: frozenset[str],
        lease_ttl: timedelta,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        max_attempts: int = 3,
        heartbeat_timeout: timedelta = timedelta(seconds=120),
        stack_dir: str = ".",
        validation_min_interval: timedelta | None = None,
        project_enabled: Callable[[str], bool] | None = None,
    ) -> None:
        self._store = store
        # The persistent store always counts runs in the database, so a restart cannot reset the retry limit.
        self._ledger: SubmissionLedger = (
            PostgresLedger(store._engine)  # noqa: SLF001 - the store has no public engine
            if isinstance(store, PostgresRequestStore)
            else MemoryLedger()
        )
        self._min_interval = (
            minimum_interval(os.environ) if validation_min_interval is None else validation_min_interval
        )
        self._workspaces = workspaces
        self._projects = allowed_projects
        # Per-project MCP switch from the database (migration 0031). Checked on every call, never cached.
        self._project_enabled = project_enabled
        self._ttl = lease_ttl
        self._clock = clock
        self._max_attempts = max_attempts
        self._heartbeat_timeout = heartbeat_timeout
        # E.6-2: changed files must be inside this folder of the clone. "." means the whole clone. Per-request stack
        # binding (E.4-2) is not built yet, so the platform uses the default until then.
        self._stack_dir = stack_dir
        self._stack = stack_parts(stack_dir)
        # Serializes claim, submit, status change and sweep inside one API process. Across processes the
        # store's compare-and-set and lease fencing still decide the winner.
        self._lock = threading.RLock()
        # Orphan folders the recovery pass could not remove. Each is logged once, not on every pass.
        self._unremovable: set[str] = set()

    # --- reads -------------------------------------------------------------

    def allows_project(self, project_slug: str) -> bool:
        if project_slug in self._projects:
            return True
        return bool(self._project_enabled and self._project_enabled(project_slug))

    def ensure_in_scope(self, request_id: str) -> None:
        """Raises ScopeError for a request outside this agent's projects or an unknown id (same message)."""
        self._scoped(request_id)

    def list_pending(self) -> list[RequestRecord]:
        now = self._clock()
        found: list[RequestRecord] = []
        for record in self._store.list_all():
            if not self.allows_project(record.project_id):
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

    def claim(self, request_id: str, holder: str, source: str = DEFAULT_SOURCE) -> tuple[RequestRecord, str]:
        with self._lock:
            return self._claim(request_id, holder, source)

    def _claim(self, request_id: str, holder: str, source: str) -> tuple[RequestRecord, str]:
        if not HOLDER_PATTERN.fullmatch(holder):
            raise ValueError("holder must be 1 to 64 letters, digits, dots, dashes or underscores.")
        now = self._clock()
        record = self._sweep(self._scoped(request_id), now)
        # M1: a revoked agent (all its sessions closed, none open) cannot claim. The check and the claim are separate
        # reads, so a revocation that commits between them can still let one claim through; the next claim is refused.
        if self._store.agent_revoked(record.project_id, holder):
            raise LeaseError(REVOKED_AGENT_TEXT)
        if record.attempts >= self._max_attempts or self._at_retry_limit(record.id):
            raise LeaseError(RETRY_LIMIT_TEXT)
        lease, token = acquire(record.id, record.state, record.lease, holder, now, self._ttl, source=source)
        # The store commits the lease first (compare and set on the version). Only the claim that won
        # the commit creates a clone, so a losing claim never touches the winner's folder.
        pending = record.with_changes(state=transition(record.state, RequestState.CLAIMED), lease=lease)
        try:
            saved = self._store.put(pending)
        except StoreConflict as exc:
            raise LeaseError("Request was changed by another claim. Claim it again.") from exc
        try:
            # The feature branch is decided at the first claim and reused by every later claim of the request.
            branch = self._workspaces.feature_branch(record.id)
            if branch is None and REQUEST_CODE_PATTERN.fullmatch(record.id) is not None:
                branch = feature_branch_name(record.id, datetime.now(UTC).date(), record.summary)
            folder = self._workspaces.create(record.id, feature_branch=branch)
        except Exception:
            # Compensate: the lease is released and the request returns to its state before the claim (Pending or
            # NeedsCorrection); the clone is absent.
            self._store.put(saved.with_changes(state=record.state, lease=None, workspace=None))
            raise
        try:
            final = self._store.put(saved.with_changes(workspace=folder))
        except Exception:
            # The clone exists but the claim was not recorded with it. Give the request back first: the lease is
            # released, so the I02-B ownership check in _discard_workspace no longer refuses the removal.
            self._store.put(saved.with_changes(state=record.state, lease=None, workspace=None))
            self._discard_workspace(record.id)
            raise
        return final, token

    def heartbeat(self, request_id: str, token: str) -> RequestRecord:
        """Proof that the agent is still working. It keeps the session alive and never extends the lease."""
        now = self._clock()
        record = self._sweep(self._scoped(request_id), now)
        lease = require_active(record.lease, token, now)
        # B1: fenced on the digest of the lease verified above, in the same transaction as the write.
        self._store.touch_session(record.id, lease.token_digest)
        return record

    def report_progress(self, request_id: str, token: str, message: str, percent: int | None) -> RequestRecord:
        """A short progress line for the dashboard (B.5). Stored as a platform event, never as code or secrets."""
        text = message.strip()
        if not 1 <= len(text) <= MAX_PROGRESS_CHARS:
            raise ValueError(f"message must be 1 to {MAX_PROGRESS_CHARS} characters.")
        if contains_secret(text):
            raise ValueError("message looks like it contains a secret. Remove it and report again.")
        if percent is not None and not 0 <= percent <= 100:
            raise ValueError("percent must be between 0 and 100.")
        now = self._clock()
        record = self._sweep(self._scoped(request_id), now)
        lease = require_active(record.lease, token, now)
        # B1: fenced on the digest of the lease verified above, in the same transaction as the insert.
        self._store.append_event(
            record.id, "request.progress", lease.holder, {"message": text, "percent": percent}, lease.token_digest
        )
        return record

    def refuse_after_retry_limit(self, request_id: str) -> None:
        """RetryLimitReached when the request was closed by the validation retry limit. The caller authorizes first."""
        record = self._scoped(request_id)
        if record.state == RequestState.FAILED and self._at_retry_limit(record.id):
            raise RetryLimitReached(self._max_attempts)

    def submit_code_diff(self, request_id: str, token: str) -> SubmitResult:
        """Store the change and check it. `accepted` closes the lease; `validation_failed` keeps it for a correction,
        until the retry limit closes the request. Refusals raise and store nothing."""
        with self._lock:
            return self._submit_code_diff(request_id, token)

    def _submit_code_diff(self, request_id: str, token: str) -> SubmitResult:
        now = self._clock()
        self.refuse_after_retry_limit(request_id)
        record = self._sweep(self._scoped(request_id), now)
        lease = require_active(record.lease, token, now)
        next_state = transition(record.state, RequestState.CODE_READY)
        failed = self._ledger.failed_runs(record.id)
        if self._limit_reached(failed):  # a crash after the last recorded failure can leave the claim open
            self._close_at_limit(record)
            raise RetryLimitReached(self._max_attempts)
        wait = retry_after_seconds(
            last_run_at=self._ledger.last_run_at(record.id), now=now, minimum_interval=self._min_interval
        )
        if wait:
            raise SubmittedTooSoon(wait)
        files, patch = self._workspaces.collect_diff(record.id)
        self._check_submission(files, patch)  # refused before anything is stored; the lease and state stay as they were
        diff_sha = hashlib.sha256(patch.encode("utf-8")).hexdigest()
        validation = self._early_check(record.id, files, patch, diff_sha, failed + 1)
        # Collecting and checking the diff takes time. The lease may have expired, or another process may have recovered
        # and reclaimed the request: refuse before save_diff, so a stale worker never overwrites the stored patch.
        require_active(self._scoped(request_id).lease, token, self._clock())
        diff_ref = self._workspaces.save_diff(record.id, patch)
        revised = record.with_changes(diff_ref=diff_ref, changed_files=files, diff_sha256=diff_sha)
        if validation is not None:
            return self._keep_for_correction(revised, lease, validation)
        saved = self._put_as_agent(revised.with_changes(state=next_state))
        # The submit closes the lease. The diff is stored, so the clone is no longer needed (E5-1).
        self._discard_workspace(record.id)
        return _submit_result(saved, ACCEPTED, self._ledger.revision_sequence(record.id, diff_sha))

    def _keep_for_correction(self, revised: RequestRecord, lease: Lease, validation: ValidationOutcome) -> SubmitResult:
        """Store the failed revision. The request stays Claimed under the same lease, which is not extended: it still
        expires, and the sweep then recovers it like any other claim."""
        saved = self._put_as_agent(revised)
        sequence = self._ledger.revision_sequence(saved.id, validation.diff_sha256)
        self._ledger.record_failed(saved.id, lease.token_digest, validation, self._clock())
        if validation.terminal:
            saved = self._close_at_limit(saved)
        return _submit_result(saved, VALIDATION_FAILED, sequence, validation)

    def _early_check(
        self, request_id: str, files: tuple[str, ...], patch: str, diff_sha: str, attempt: int
    ) -> ValidationOutcome | None:
        """The failed outcome of the pre-init checks, or None. None is not a pass: the full run still decides."""
        if not isinstance(self._workspaces, Workspaces):
            return None  # a stand-in has no source to check against
        try:
            bound = self._workspaces.binding(request_id)
            if bound is None:
                return None
            request = ValidationInput(
                request_id=request_id,
                source_repo=Path(str(bound["source"])),
                base_branch=str(bound["base_branch"]),
                base_sha=str(bound["base_sha"]),
                patch=patch,
                diff_sha256=diff_sha,
                stack_dir=str(bound["stack_dir"]),
                feature_branch=bound.get("feature_branch"),
            )
            # The same scoped trust as the full run: the early check reads the source's base files too.
            with claim_git_config(None, canonical_trusted_paths(request.source_repo)):
                findings = early_findings(request, files)
        except (GitError, OSError, WorkspaceError) as exc:
            logger.warning("early check of %s could not run; the full run decides: %s", request_id, type(exc).__name__)
            return None
        if not findings:
            return None
        return build_outcome(request, FAILED, "pre_init", findings, attempt=attempt, max_attempts=self._max_attempts)

    def _limit_reached(self, failed_runs: int) -> bool:
        return decide_retry(attempts=failed_runs, max_attempts=self._max_attempts).outcome is RetryOutcome.FAILED

    def _at_retry_limit(self, request_id: str) -> bool:
        return self._limit_reached(self._ledger.failed_runs(request_id))

    def _close_at_limit(self, record: RequestRecord) -> RequestRecord:
        """F10-2: Failed is stored and the lease is released in one write. The clone goes after it."""
        closed = record.with_changes(state=transition(record.state, RequestState.FAILED), lease=None, workspace=None)
        saved = self._put_as_agent(closed)
        self._discard_workspace(record.id)
        return saved

    def update_status(self, request_id: str, token: str, target: RequestState) -> RequestRecord:
        with self._lock:
            return self._update_status(request_id, token, target)

    def _update_status(self, request_id: str, token: str, target: RequestState) -> RequestRecord:
        if target not in AGENT_TARGET_STATES:
            raise ValueError("The agent may set only Pending or Failed. Other states are set by the platform.")
        now = self._clock()
        record = self._sweep(self._scoped(request_id), now)
        require_active(record.lease, token, now)
        next_state = transition(record.state, target)
        updated = record.with_changes(state=next_state, lease=None, workspace=None)
        # Store first: if the store refuses the change, the lease holder keeps its clone (T-2.4, E5-1).
        saved = self._put_as_agent(updated)
        self._discard_workspace(record.id)  # released or failed: the clone is never kept
        return saved

    def withdraw(self, request_id: str, project_id: str) -> RequestRecord:
        """D-043: withdraw an eligible request. The caller (the REST route) has already checked who may do it.

        The state change and the lease close are one store write: an open claim is closed with it, so the agent's
        next heartbeat or submit is refused as stale. The clone is removed only after that write. A request that
        is submitted or in any other state is refused with the state named. No Terraform state or infrastructure is
        touched: code-authoring states have no apply in progress."""
        with self._lock:
            now = self._clock()
            record = self._store.get(request_id)
            if record is None or str(record.project_id) != str(project_id):
                raise ScopeError(NOT_IN_SCOPE)
            record, _ = self._recover(record, now)
            if record.state not in WITHDRAWABLE:
                raise TransitionError(f"A {record.state.value} request cannot be withdrawn.")
            withdrawn = record.with_changes(
                state=transition(record.state, RequestState.REJECTED), lease=None, workspace=None
            )
            try:
                saved = self._store.put(withdrawn)
            except StoreConflict as exc:
                raise TransitionError(
                    "The request changed while it was being withdrawn. Reload it and try again."
                ) from exc
            self._discard_workspace(record.id)
            return saved

    def sweep_all(self) -> dict[str, int]:
        """Recovery pass (B.6). Runs at startup, then on an interval. Safe to run any number of times.

        1. Expired claims go back to Pending (or Failed after the last attempt); their clones are removed.
        2. Sessions with an active claim and no heartbeat within the timeout are marked lost. The claim is kept
           until its lease expires, so a slow agent is never robbed of work it is still doing.
        3. Clone folders with no live lease (not expired and not released) are removed, each one logged by its
           request id. A folder with a live lease and the _diffs folder are never removed.
        The API runs this pass first at startup (main._sweep_loop), so orphans from a crash go at startup.
        """
        with self._lock:
            return self._sweep_all_locked()

    def _sweep_all_locked(self) -> dict[str, int]:
        now = self._clock()
        recovered = 0
        for record in self._store.list_all():
            if not _lease_must_close(record, now):
                continue
            # A lost write (another sweeper or a new claim got there first) is not counted as a recovery.
            _, wrote = self._recover(record, now)
            if wrote:
                recovered += 1
        lost = self._store.mark_lost_sessions(now - self._heartbeat_timeout)
        orphans = 0
        for name in self._workspaces.list_request_folders():
            if self._remove_orphan(name, now):
                orphans += 1
        return {"recovered": recovered, "lost_sessions": lost, "orphans_removed": orphans}

    def _remove_orphan(self, name: str, now: datetime) -> bool:
        """Removes one clone folder that no live lease owns. Returns True when it was removed (B3).

        The lease is read fresh and the folder is removed under the queue lock, so a claim in this process cannot
        commit a lease and create the folder between the check and the removal. A snapshot from earlier in the pass
        is never used: it may show a claim that has since been recovered and claimed again."""
        # B3 cross-process: the store's request lock makes a claim in another process wait until this check and removal
        # are done (the claim commits its lease under the same row lock).
        with self._lock, self._store.lock_request(name):
            if self._has_live_lease(name, now):
                return False
            try:
                self._workspaces.remove(name)
            except OSError as exc:
                # One folder that cannot be removed must not stop the recovery of the others. It is logged once.
                # Only the error type is logged: its text contains the local path.
                if name not in self._unremovable:
                    self._unremovable.add(name)
                    logger.warning(
                        "orphan workspace %s could not be removed and is skipped: %s", name, type(exc).__name__
                    )
                return False
        logger.info("recovery pass removed orphan workspace %s (no live lease)", name)
        return True

    # --- internals ---------------------------------------------------------

    def _check_submission(self, files: tuple[str, ...], patch: str) -> None:
        """E.6-2 and E.6-3, minimal form. The messages give counts and the stack folder only, never file contents."""
        outside = files_outside_stack(files, self._stack)
        if outside:
            raise ValueError(
                f"Submission refused: {len(outside)} changed file(s) are outside the stack directory "
                f"'{self._stack_dir}'. Nothing was stored."
            )
        if diff_too_large(patch):
            raise ValueError(
                f"Submission refused: the diff is larger than {MAX_DIFF_BYTES} bytes. "
                "Split the change into smaller submissions. Nothing was stored."
            )

    def _put_as_agent(self, record: RequestRecord) -> RequestRecord:
        """A write made for a lease holder. A lost compare-and-set means the request moved on: the agent is stale."""
        try:
            return self._store.put(record)
        except StoreConflict as exc:
            raise LeaseError("Request changed while the agent was working. Claim it again.") from exc

    def _scoped(self, request_id: str) -> RequestRecord:
        record = self._store.get(request_id)
        if record is None or not self.allows_project(record.project_id):
            raise ScopeError(NOT_IN_SCOPE)
        return record

    def _sweep(self, record: RequestRecord, now: datetime) -> RequestRecord:
        """A claim whose lease has run out goes back to Pending and its clone is removed (T2-02).
        After the last allowed attempt it becomes Failed instead, so no retry loop can start (B.6).
        A CodeReady request whose lease has run out keeps its state and revisions; only the lease closes."""
        with self._lock:
            current, _ = self._recover(record, now)
        return current

    def _recover(self, record: RequestRecord, now: datetime) -> tuple[RequestRecord, bool]:
        """Closes an expired lease. Returns the current record, and True only when this call made the change.

        A concurrent sweep or claim that writes first makes this write stale (StoreConflict). That is not an error:
        the request is read again, the other writer owns it now, and nothing is removed here (B2)."""
        if not _lease_must_close(record, now):
            return record, False
        if record.state == RequestState.CODE_READY:
            try:
                saved = self._store.put(record.with_changes(lease=None))
            except StoreConflict:
                return self._reread(record), False
            self._discard_workspace(record.id)
            return saved, True
        next_state = RequestState.FAILED if record.attempts >= self._max_attempts else RequestState.PENDING
        released = record.with_changes(state=next_state, lease=None, workspace=None)
        # Write the state first. The compare-and-set refuses a stale record (StoreConflict), so a sweeper that
        # lost the race never deletes a clone that belongs to someone else. Only the winner removes the clone.
        try:
            saved = self._store.put(released)
        except StoreConflict:
            return self._reread(record), False
        self._discard_workspace(record.id)
        return saved, True

    def _reread(self, record: RequestRecord) -> RequestRecord:
        """The stored record after a lost write. It is the truth now; a missing record falls back to the one read."""
        current = self._store.get(record.id)
        return current if current is not None else record

    def _has_live_lease(self, request_id: str, now: datetime) -> bool:
        """True when the request's current record holds a lease that has not expired and is not released."""
        current = self._store.get(request_id)
        return current is not None and current.lease is not None and is_active(current.lease, now)

    def _discard_workspace(self, request_id: str) -> None:
        """The one removal path for a request's clone (E5-1). Called only after the lease change is stored.

        I02-B: a store that checks ownership (PostgresRequestStore) removes the clone only when no lease is open on the
        request, under the request row lock. When it refuses, the folder is kept and logged; the recovery pass decides
        later. A folder that cannot be removed now is left for the recovery pass, which removes it at startup and on
        each interval. The state change is not undone for it. Only the error type is logged, because the error text
        contains the local path."""
        guard = getattr(self._store, "remove_clone_if_unclaimed", None)
        try:
            if guard is None:
                self._workspaces.remove(request_id)
            elif not guard(request_id, lambda: self._workspaces.remove(request_id)):
                logger.info("workspace of %s kept: a live claim owns it; the recovery pass decides.", request_id)
        except OSError as exc:
            logger.warning(
                "workspace of %s could not be removed now; the recovery pass retries: %s",
                request_id,
                type(exc).__name__,
            )
