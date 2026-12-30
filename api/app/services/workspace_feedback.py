"""The one validation response shape, for Cursor and for the dashboard (F04).

Built from the validation outcome, or from the stored findings (ValidationOutcome.errors()), with the same result.
Codes and repository paths only: the platform suggests no Terraform and never edits it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Final

from app.domain.validation_feedback import sanitize_findings
from app.domain.validation_retry import RetryOutcome, decide_retry
from app.services.validation import FAILED, PASSED, UNAVAILABLE, ValidationOutcome

MAX_RESPONSE_FINDINGS: Final = 20
PENDING_STATUSES: Final = ("queued", "not_run")
FEEDBACK_FIELDS: Final = (
    "request_id",
    "status",
    "attempt",
    "max_attempts",
    "retries_remaining",
    "terminal",
    "next_action",
    "findings",
    "omitted_count",
    "base_sha",
    "diff_sha256",
    "mode",
)


def feedback_response(
    request_id: str,
    *,
    status: str,
    attempt: int,
    max_attempts: int,
    findings: Sequence[object],
    diff_sha256: str,
    base_sha: str,
    mode: str = "real",
    omitted: int = 0,
) -> dict[str, Any]:
    """`attempt` is the run number as recorded: failed runs before it, plus one."""
    if status not in (PASSED, FAILED, UNAVAILABLE):
        raise ValueError("unknown validation status")
    # Only a failed run uses up an attempt. An unavailable tool does not.
    used = attempt if status == FAILED else attempt - 1
    exhausted = (
        status != PASSED and decide_retry(attempts=used, max_attempts=max_attempts).outcome is RetryOutcome.FAILED
    )
    if status == PASSED:
        next_action = "none"
    elif exhausted:
        next_action = "operator_review"
    else:
        next_action = "correct_and_resubmit" if status == FAILED else "retry_later"
    clean = sanitize_findings(findings)
    shown = clean.findings[:MAX_RESPONSE_FINDINGS]
    retryable = status != PASSED and not exhausted
    return {
        "request_id": request_id,
        "status": status,
        "attempt": attempt,
        "max_attempts": max_attempts,
        "retries_remaining": 0 if status == PASSED else max(0, max_attempts - used),
        "terminal": exhausted,
        "next_action": next_action,
        "findings": [{**item.model_dump(), "retryable": retryable} for item in shown],
        "omitted_count": omitted + clean.dropped_count + len(clean.findings) - len(shown),
        "base_sha": base_sha,
        "diff_sha256": diff_sha256,
        "mode": mode,
    }


def pending_response(
    request_id: str,
    *,
    status: str,
    attempt: int,
    max_attempts: int,
    diff_sha256: str,
    base_sha: str,
    failed_attempts: int = 0,
    mode: str = "real",
) -> dict[str, Any]:
    """Same keys as `feedback_response` while validation is queued or was not started. Never a pass."""
    if status not in PENDING_STATUSES:
        raise ValueError("unknown pending validation status")
    exhausted = decide_retry(attempts=failed_attempts, max_attempts=max_attempts).outcome is RetryOutcome.FAILED
    return {
        "request_id": request_id,
        "status": status,
        "attempt": attempt,
        "max_attempts": max_attempts,
        "retries_remaining": 0 if exhausted else max(0, max_attempts - failed_attempts),
        "terminal": exhausted,
        "next_action": "operator_review" if exhausted else "retry_later",
        "findings": [],
        "omitted_count": 0,
        "base_sha": base_sha,
        "diff_sha256": diff_sha256,
        "mode": mode,
    }


def outcome_response(request_id: str, outcome: ValidationOutcome, max_attempts: int) -> dict[str, Any]:
    stored = outcome.errors()
    return feedback_response(
        request_id,
        status=outcome.status,
        attempt=outcome.attempt,
        max_attempts=max_attempts,
        findings=stored,
        diff_sha256=outcome.diff_sha256,
        base_sha=outcome.base_sha,
        mode=outcome.mode,
        omitted=outcome.feedback.dropped_count + len(outcome.feedback.findings) - len(stored),
    )
