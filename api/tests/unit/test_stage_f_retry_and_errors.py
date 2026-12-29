"""Stage F structured errors, retry limit and concurrency (phase 02f, F.10): T-F10-01 to T-F10-05.

T-F10-01 (domain part) and T-F10-02 test app/domain/validation_feedback.py and app/domain/validation_retry.py. The
MCP response shape, the persisted Failed state, the advisory lock and the minimum interval are pending.
"""

from __future__ import annotations

import pytest

from app.domain.validation_feedback import FINDING_FIELDS, sanitize_findings
from app.domain.validation_retry import RetryOutcome, RetryReason, decide_retry

pending_F10 = pytest.mark.xfail(strict=True, reason="F.10 not implemented")
pending_F10_1 = pytest.mark.xfail(strict=True, reason="F.10-1 shape: domain model differs (owner review)")


def test_T_F10_01_finding_carries_identifiers_only_and_no_free_text() -> None:
    raw = [
        {
            "finding_code": "format_differs",
            "rule_id": "TF-001",
            "path": "stacks/uat/network/main.tf",
            "line": 3,
            "message_code": "fmt_check_failed",
            "severity": "error",
            "retryable": True,
            "message": "free text that must never be stored",
            "expression": "var.secret_value",
        },
        {
            "finding_code": "bad",
            "rule_id": "TF-002",
            "path": "/abs/main.tf",
            "message_code": "x",
            "severity": "error",
            "retryable": False,
        },
    ]

    feedback = sanitize_findings(raw)

    assert feedback.dropped_count == 1
    assert len(feedback.findings) == 1
    kept = feedback.findings[0].model_dump()
    assert set(kept) == {"finding_code", "rule_id", "path", "line", "message_code", "severity", "retryable"}
    assert "free text" not in repr(feedback)


@pending_F10_1
def test_T_F10_01_mcp_response_shape_follows_domain_model() -> None:
    """Expected: submit_code_diff returns validation_failed with findings in the validation_feedback shape.

    The phase doc (F10-1) names {check, code, file, line, message, hint}. That differs from the domain model, which is
    the source of truth for shape: {finding_code, rule_id, path, line, message_code, severity, retryable}, with no
    free-text field. The test follows the domain model. The difference is for owner review; the domain code is not
    changed here.
    """
    assert set(FINDING_FIELDS) == {"finding_code", "rule_id", "path", "line", "message_code", "severity", "retryable"}
    raise NotImplementedError("submit_code_diff validation_failed response (F10-1) is not wired yet")


def test_T_F10_02_attempt_beyond_limit_moves_to_failed_with_retry_limit() -> None:
    below = decide_retry(attempts=4, max_attempts=5)
    at_limit = decide_retry(attempts=5, max_attempts=5)

    assert below.outcome is RetryOutcome.CONTINUE
    assert at_limit.outcome is RetryOutcome.FAILED
    assert at_limit.reason is RetryReason.RETRY_LIMIT


def test_T_F10_02_max_attempts_has_no_default() -> None:
    with pytest.raises(TypeError):
        decide_retry(attempts=0)  # type: ignore[call-arg]


@pending_F10
def test_T_F10_02_request_state_becomes_failed_with_retry_limit_reason() -> None:
    """Expected: the request row moves to Failed with reason retry_limit and a validation_runs row is written."""
    raise NotImplementedError("persisted Failed state and validation_runs rows (F10-2) are not written yet")


@pending_F10
def test_T_F10_03_two_concurrent_runs_on_one_stack_are_serialized() -> None:
    """Expected: a PostgreSQL advisory lock keyed by project, target and stack serializes two runs on one stack."""
    raise NotImplementedError("advisory lock (F10-3) is not implemented")


@pending_F10
def test_T_F10_04_runs_on_different_stacks_are_not_blocked() -> None:
    """Expected: two runs on different stack directories both proceed while the advisory lock is held for one."""
    raise NotImplementedError("advisory lock (F10-3) is not implemented")


@pending_F10
def test_T_F10_05_minimum_interval_refused_with_retry_hint() -> None:
    """Expected: a submission sooner than SBE_VALIDATION_MIN_INTERVAL_SECONDS is refused with a retry hint."""
    raise NotImplementedError("minimum interval between submissions (F10-2) is not implemented")
