"""OpenAPI for GET .../validation describes feedback as the F04 object, not an untyped dict.

No database: the schema is taken from the route's response model, and the payload is the dict
feedback_response already returns. The live contract test is separate and is not run here.
"""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.routers.validation_api import ValidationFeedbackOut, ValidationReportOut
from app.services.validation import FAILED, PASSED, UNAVAILABLE
from app.services.workspace_feedback import FEEDBACK_FIELDS, PENDING_STATUSES, feedback_response

FINDING = {
    "finding_code": "terraform_validate",
    "rule_id": "terraform-validate",
    "path": "network",
    "message_code": "terraform_validate",
    "severity": "error",
    "retryable": True,
}
FIXED: dict[str, Any] = {"diff_sha256": "d" * 64, "base_sha": "b" * 40, "max_attempts": 3}
FEEDBACK_STATUSES = (PASSED, FAILED, UNAVAILABLE)


def _schema() -> dict[str, Any]:
    schema: dict[str, Any] = ValidationReportOut.model_json_schema()
    return schema


def _feedback_object(schema: dict[str, Any]) -> dict[str, Any]:
    feedback = schema["properties"]["feedback"]
    for node in feedback.get("anyOf", [feedback]):
        if node.get("type") == "null":
            continue
        if "$ref" in node:
            name = node["$ref"].rsplit("/", 1)[-1]
            resolved: dict[str, Any] = schema["$defs"][name]
            return resolved
        if node.get("type") == "object" and "properties" in node:
            return node
    raise AssertionError("feedback is not a described object in the OpenAPI schema")


def test_openapi_feedback_is_an_object_with_the_cursor_fields() -> None:
    schema = _schema()
    feedback = _feedback_object(schema)

    assert tuple(feedback["properties"]) == FEEDBACK_FIELDS
    assert set(feedback["required"]) == set(FEEDBACK_FIELDS)
    assert "additionalProperties" not in feedback or feedback["additionalProperties"] is not True


def test_openapi_status_values_are_only_those_feedback_response_returns() -> None:
    status = _feedback_object(_schema())["properties"]["status"]
    allowed = set(status.get("enum") or [])

    assert allowed == set(FEEDBACK_STATUSES)
    assert allowed.isdisjoint(PENDING_STATUSES)


@pytest.mark.parametrize("status", FEEDBACK_STATUSES)
def test_feedback_response_round_trips_unchanged(status: str) -> None:
    payload = feedback_response("req-0101", status=status, attempt=1, findings=[FINDING], **FIXED)

    assert tuple(payload) == FEEDBACK_FIELDS
    assert payload["status"] == status
    dumped = ValidationFeedbackOut.model_validate(payload).model_dump()
    assert dumped == payload
    assert dumped["findings"][0]["message_code"] == FINDING["message_code"]


@pytest.mark.parametrize("status", PENDING_STATUSES)
def test_pending_statuses_are_not_feedback_response_values(status: str) -> None:
    with pytest.raises(ValueError, match="unknown validation status"):
        feedback_response("req-0101", status=status, attempt=1, findings=[], **FIXED)
    with pytest.raises(ValidationError):
        ValidationFeedbackOut.model_validate(
            {
                "request_id": "req-0101",
                "status": status,
                "attempt": 1,
                "max_attempts": 3,
                "retries_remaining": 3,
                "terminal": False,
                "next_action": "retry_later",
                "findings": [],
                "omitted_count": 0,
                "base_sha": FIXED["base_sha"],
                "diff_sha256": FIXED["diff_sha256"],
                "mode": "real",
            }
        )
