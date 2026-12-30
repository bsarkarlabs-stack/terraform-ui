"""T-F04: one response shape for both consumers, safe content, bounded retries and terminal exhaustion."""

from __future__ import annotations

import json
from typing import Any

from app.domain.validation_feedback import sanitize_findings
from app.services.validation import ValidationOutcome
from app.services.workspace_feedback import (
    FEEDBACK_FIELDS,
    MAX_RESPONSE_FINDINGS,
    feedback_response,
    outcome_response,
    pending_response,
)

FINDING = {
    "finding_code": "terraform_validate",
    "rule_id": "terraform-validate",
    "path": "network",
    "message_code": "terraform-validate".replace("-", "_"),
    "severity": "error",
    "retryable": True,
}
FIXED: dict[str, Any] = {"diff_sha256": "d" * 64, "base_sha": "b" * 40, "max_attempts": 3}


def outcome(status: str, attempt: int, count: int = 1) -> ValidationOutcome:
    return ValidationOutcome(
        status=status,
        stage="checks",
        feedback=sanitize_findings([FINDING] * count),
        attempt=attempt,
        terminal=False,
        base_sha=FIXED["base_sha"],
        diff_sha256=FIXED["diff_sha256"],
    )


def test_outcome_and_stored_findings_give_the_same_response() -> None:
    run = outcome("failed", 1)
    stored = json.loads(json.dumps(run.errors()))

    assert outcome_response("req-0101", run, 3) == feedback_response(
        "req-0101", status="failed", attempt=1, findings=stored, **FIXED
    )


def test_retries_are_bounded_and_exhaustion_is_terminal() -> None:
    seen = [outcome_response("req-0101", outcome("failed", attempt), 3) for attempt in (1, 2, 3)]

    assert [item["retries_remaining"] for item in seen] == [2, 1, 0]
    assert [item["terminal"] for item in seen] == [False, False, True]
    assert [item["next_action"] for item in seen] == ["correct_and_resubmit"] * 2 + ["operator_review"]
    assert seen[2]["findings"][0]["retryable"] is False


def test_unavailable_uses_no_attempt_and_is_not_a_pass() -> None:
    response = outcome_response("req-0101", outcome("unavailable", 3), 3)

    assert (response["retries_remaining"], response["terminal"], response["next_action"]) == (1, False, "retry_later")


def test_findings_are_bounded_and_unsafe_content_is_dropped() -> None:
    unsafe = {**FINDING, "path": "/etc/passwd", "message": 'password = "x"'}
    response = feedback_response("req-0101", status="failed", attempt=1, findings=[FINDING] * 30 + [unsafe], **FIXED)

    assert len(response["findings"]) == MAX_RESPONSE_FINDINGS
    assert response["omitted_count"] == 11
    assert "passwd" not in json.dumps(response)
    big = outcome_response("req-0101", outcome("failed", 1, count=100), 3)
    assert len(big["findings"]) + big["omitted_count"] == 100


def test_pending_payload_uses_the_same_domain_fields() -> None:
    queued = pending_response(
        "req-0101", status="queued", attempt=1, failed_attempts=0, **FIXED
    )
    finished = feedback_response("req-0101", status="failed", attempt=1, findings=[FINDING], **FIXED)

    assert tuple(queued) == FEEDBACK_FIELDS
    assert tuple(finished) == FEEDBACK_FIELDS
    assert (queued["status"], queued["findings"], queued["next_action"]) == ("queued", [], "retry_later")
    assert queued["retries_remaining"] == 3 and queued["terminal"] is False
