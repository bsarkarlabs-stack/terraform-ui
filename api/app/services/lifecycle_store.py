"""PostgreSQL side of Stage F: validation results, the local commit and the state moves (migration 0010).

A request stays CodeReady until its local commit exists, then moves to Validated and CodeCommitted in one
transaction. A definitive promotion refusal moves it to NeedsCorrection; a temporary one leaves it CodeReady.
Every write locks the request row and moves the state with a state_version compare-and-set. A result for a diff that
is no longer the latest revision, or for a request that has left the expected state, changes nothing. Dashboard
updates are `request.progress` events.

ValidationPipeline is the callable for `build_mcp(validate=...)`: validate, then make the one local commit. Calling
it again after an interruption resumes from the stored result.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, Engine, func, insert, select, update

from app.db.schema import code_revisions, local_commits, platform_events, request_events, requests, validation_results
from app.domain.request_state import RequestState, transition
from app.domain.validation_feedback import sanitize_findings
from app.integrations.source_hosts import SourceHostConfig
from app.services.audit import record as audit_record
from app.services.local_promotion import (
    LocalPromoter,
    Promotion,
    PromotionError,
    ensure_fixture_repo,
    postgres_lock,
)
from app.services.validation import FAILED, PASSED, ValidationInput, ValidationOutcome, ValidationService

logger = logging.getLogger("sbe.lifecycle")
PROMOTION_DIR = "_promotion"  # starts with "_", so it can never be a request folder
# Refusals that the same submission can never get past. Every other one is temporary.
DEFINITIVE_REFUSALS = frozenset(
    {
        "base_moved",
        "content_differs",
        "diff_digest_mismatch",
        "patch_does_not_apply",
        "pipeline_file_in_patch",
        "secret_in_patch",
        "empty_diff",
    }
)


class PostgresLifecycleStore:
    """Implements ValidationStore and PromotionStore."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def failed_attempts(self, request_id: str) -> int:
        with self._engine.connect() as conn:
            return int(
                conn.execute(
                    select(func.count())
                    .select_from(validation_results.join(requests, requests.c.id == validation_results.c.request_id))
                    .where(requests.c.code == request_id, validation_results.c.status == "failed")
                ).scalar_one()
            )

    def stored_pass(self, request_id: str, diff_sha256: str, base_sha: str) -> ValidationOutcome | None:
        """The passed result for this diff and base, to resume after an interruption or a temporary refusal."""
        with self._engine.connect() as conn:
            row = conn.execute(
                select(validation_results.c.base_sha, validation_results.c.mode)
                .select_from(validation_results.join(requests, requests.c.id == validation_results.c.request_id))
                .where(
                    requests.c.code == request_id,
                    requests.c.state.in_([RequestState.CODE_READY.value, RequestState.CODE_COMMITTED.value]),
                    validation_results.c.base_sha == base_sha,
                    validation_results.c.diff_sha256 == diff_sha256,
                    validation_results.c.status == PASSED,
                )
                .limit(1)
            ).first()
        if row is None:
            return None
        return ValidationOutcome(PASSED, "checks", sanitize_findings([]), 1, False, row.base_sha, diff_sha256, row.mode)

    def record(self, request_id: str, outcome: ValidationOutcome) -> bool:
        with self._engine.begin() as conn:
            row, revision = self._locked(conn, request_id)
            if row.state != RequestState.CODE_READY.value or revision.diff_sha256 != outcome.diff_sha256:
                logger.warning("validation result of %s is stale and was not recorded", request_id)
                return False
            conn.execute(
                insert(validation_results).values(
                    project_id=row.project_id,
                    request_id=row.id,
                    code_revision_id=revision.id,
                    diff_sha256=outcome.diff_sha256,
                    base_sha=outcome.base_sha[:40],
                    status=outcome.status,
                    mode=outcome.mode,
                    errors=outcome.errors(),
                )
            )
            # A pass moves nothing yet: record_commit does, once the commit exists.
            if outcome.next_state is RequestState.NEEDS_CORRECTION:
                self._move(conn, row, outcome.next_state, f"validation {outcome.status}")
            self._publish(conn, row, f"Validation {outcome.status}.", "request.validate", {"state": outcome.status})
        return True

    def may_commit(self, request_id: str, diff_sha256: str, base_sha: str) -> bool:
        with self._engine.begin() as conn:
            row, revision = self._locked(conn, request_id)
            if row.state not in (RequestState.CODE_READY.value, RequestState.CODE_COMMITTED.value):
                return False
            if revision.diff_sha256 != diff_sha256:
                return False
            return (
                conn.execute(
                    select(validation_results.c.id)
                    .where(
                        validation_results.c.code_revision_id == revision.id,
                        validation_results.c.base_sha == base_sha,
                        validation_results.c.status == PASSED,
                    )
                    .limit(1)
                ).first()
                is not None
            )

    def record_commit(self, request_id: str, diff_sha256: str, base_sha: str, branch: str, commit_sha: str) -> None:
        with self._engine.begin() as conn:
            row, revision = self._locked(conn, request_id)
            existing = conn.execute(
                select(local_commits.c.commit_sha).where(
                    local_commits.c.request_id == row.id, local_commits.c.code_revision_id == revision.id
                )
            ).scalar_one_or_none()
            if existing is not None:
                if existing != commit_sha:
                    raise PromotionError("content_differs")
                return
            validation = conn.execute(
                select(validation_results.c.id)
                .where(
                    validation_results.c.code_revision_id == revision.id,
                    validation_results.c.diff_sha256 == diff_sha256,
                    validation_results.c.base_sha == base_sha,
                    validation_results.c.status == PASSED,
                )
                .limit(1)
            ).scalar_one_or_none()
            if row.state != RequestState.CODE_READY.value or validation is None:
                raise PromotionError("not_validated")
            conn.execute(
                insert(local_commits).values(
                    project_id=row.project_id,
                    request_id=row.id,
                    code_revision_id=revision.id,
                    validation_result_id=validation,
                    diff_sha256=diff_sha256,
                    branch=branch,
                    base_sha=base_sha,
                    commit_sha=commit_sha,
                )
            )
            self._move(conn, row, RequestState.VALIDATED, "validation passed")
            row, _ = self._locked(conn, request_id)
            self._move(conn, row, RequestState.CODE_COMMITTED, "local commit")
            self._publish(conn, row, f"Local commit on {branch}.", "request.commit", {"state": "CodeCommitted"})

    def refuse(self, request_id: str, outcome: ValidationOutcome, reason: str) -> None:
        """Record a refused promotion. A definitive one is a failed result and moves to NeedsCorrection."""
        with self._engine.begin() as conn:
            row, revision = self._locked(conn, request_id)
            if reason in DEFINITIVE_REFUSALS and row.state == RequestState.CODE_READY.value:
                code = reason.replace("_", "-")
                conn.execute(
                    insert(validation_results).values(
                        project_id=row.project_id,
                        request_id=row.id,
                        code_revision_id=revision.id,
                        diff_sha256=outcome.diff_sha256,
                        base_sha=outcome.base_sha[:40],
                        status=FAILED,
                        mode=outcome.mode,
                        errors=[
                            {
                                "finding_code": reason,
                                "rule_id": code,
                                "path": "stack",
                                "message_code": reason,
                                "severity": "error",
                                "retryable": True,
                            }
                        ],
                    )
                )
                self._move(conn, row, RequestState.NEEDS_CORRECTION, f"local commit refused: {reason}")
            message = f"Local commit refused: {reason}."
            self._publish(conn, row, message, "request.commit", {"reason": reason}, outcome="denied")

    def _locked(self, conn: Connection, request_id: str) -> tuple[Any, Any]:
        row = conn.execute(
            select(requests.c.id, requests.c.project_id, requests.c.state, requests.c.state_version)
            .where(requests.c.code == request_id)
            .with_for_update()
        ).one()
        revision = conn.execute(
            select(code_revisions.c.id, code_revisions.c.diff_sha256)
            .where(code_revisions.c.request_id == row.id)
            .order_by(code_revisions.c.sequence.desc())
            .limit(1)
        ).one()
        return row, revision

    def _move(self, conn: Connection, row: Any, target: RequestState, reason: str) -> None:
        state = transition(RequestState(row.state), target).value
        moved = conn.execute(
            update(requests)
            .where(requests.c.id == row.id, requests.c.state_version == row.state_version)
            .values(state=state, state_version=row.state_version + 1, updated_at=func.now())
        )
        if moved.rowcount != 1:
            raise PromotionError("request_changed")
        conn.execute(
            insert(request_events).values(
                project_id=row.project_id,
                request_id=row.id,
                from_state=row.state,
                to_state=state,
                actor_type="system",
                actor_id="platform",
                reason=reason,
            )
        )

    def _publish(
        self,
        conn: Connection,
        row: Any,
        message: str,
        action: str,
        detail: dict[str, Any],
        *,
        outcome: str = "allowed",
    ) -> None:
        conn.execute(
            insert(platform_events).values(
                project_id=row.project_id,
                event_type="request.progress",
                request_id=row.id,
                actor_type="system",
                actor_id="platform",
                payload={"message": message, "percent": None},
            )
        )
        audit_record(
            conn,
            project_id=row.project_id,
            actor_type="system",
            actor_id="platform",
            action=action,
            outcome=outcome,
            target_type="request",
            target_id=str(row.id),
            request_id=row.id,
            detail=detail,
        )


class ValidationPipeline:
    def __init__(
        self,
        engine: Engine,
        work_dir: Path,
        *,
        max_attempts: int,
        wait_seconds: float = 900.0,
        promotion_root: Path | None = None,
    ) -> None:
        """git runs inside the promotion repository, so the application passes a promotion_root the agent cannot
        write. The default (inside work_dir) is for tests only."""
        self._promotion = promotion_root if promotion_root is not None else work_dir / PROMOTION_DIR
        self._store = PostgresLifecycleStore(engine)
        self._service = ValidationService(work_dir, self._store, max_attempts=max_attempts, wait_seconds=wait_seconds)
        self._lock = postgres_lock(engine)

    def __call__(self, request: ValidationInput) -> Promotion | ValidationOutcome:
        """The local commit, or the outcome when the request did not pass."""
        outcome = self._store.stored_pass(request.request_id, request.diff_sha256, request.base_sha)
        if outcome is None:
            outcome = self._service.validate(request)
        if outcome.status != PASSED or not outcome.recorded:
            return outcome
        name = hashlib.sha256(str(request.source_repo).encode()).hexdigest()[:16]
        repo = self._promotion / f"{name}.git"
        try:
            with self._lock(f"sbe-fixture:{repo}"):
                ensure_fixture_repo(request.source_repo, repo, request.base_branch)
            promoter = LocalPromoter(
                SourceHostConfig("github", "local/fixture", str(repo)), self._store, lock=self._lock
            )
            return promoter.promote(request.request_id, request.patch, request.base_branch, request.base_sha, outcome)
        except PromotionError as exc:
            self._store.refuse(request.request_id, outcome, exc.reason)
            raise
