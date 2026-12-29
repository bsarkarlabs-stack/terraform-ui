"""Unit tests for the E.17 validation feedback contract. No database, no network, no AWS.

Secret-looking samples are fake and only shaped to match the B.8 value rules.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import ValidationError

from app.domain.validation_feedback import (
    MAX_FINDINGS,
    ValidationFeedback,
    ValidationFinding,
    sanitize_findings,
)

FAKE_AWS_KEY_SHAPE = "AKIA0000000000000000"
FAKE_GITHUB_TOKEN_SHAPE = "ghp_" + "0" * 24


def _finding(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "finding_code": "unknown_argument",
        "rule_id": "TF-001",
        "path": "modules/network/main.tf",
        "line": 12,
        "message_code": "argument_not_in_schema",
        "severity": "error",
        "retryable": True,
    }
    base.update(overrides)
    return base


def test_T_E17_01_error_shape_has_only_the_allowlisted_fields() -> None:
    finding = ValidationFinding.model_validate(_finding())

    assert set(finding.model_dump()) == {
        "finding_code",
        "rule_id",
        "path",
        "line",
        "message_code",
        "severity",
        "retryable",
    }
    assert finding.line == 12
    assert finding.severity == "error"
    assert finding.retryable is True


def test_T_E17_01_line_is_optional_and_feedback_is_immutable() -> None:
    finding = ValidationFinding.model_validate(_finding(line=None))

    assert finding.line is None
    with pytest.raises(ValidationError):
        finding.path = "other.tf"  # type: ignore[misc]


def test_T_E17_01_unknown_field_is_refused() -> None:
    with pytest.raises(ValidationError):
        ValidationFinding.model_validate(_finding(content='resource "aws_instance" "x" {}'))


def test_T_E17_01_json_schema_forbids_additional_properties() -> None:
    schema = ValidationFinding.model_json_schema()

    assert schema.get("additionalProperties") is False


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "C:/repo/main.tf",
        "C:main.tf",
        "modules\\network\\main.tf",
        "\\\\server\\share\\main.tf",
        "~/main.tf",
        "../outside.tf",
        "modules/../../outside.tf",
        "modules/./main.tf",
        "modules//main.tf",
        "",
        "dir with space/main.tf",
        'quoted"/main.tf',
        "x" * 256,
    ],
)
def test_T_E17_01_path_must_be_repository_relative(path: str) -> None:
    with pytest.raises(ValidationError):
        ValidationFinding.model_validate(_finding(path=path))


@pytest.mark.parametrize("path", ["modules/network/main.tf", ".terraform.lock.hcl", "main.tf"])
def test_T_E17_01_repository_relative_paths_are_accepted(path: str) -> None:
    assert ValidationFinding.model_validate(_finding(path=path)).path == path


@pytest.mark.parametrize("line", [0, -1, 1_000_001, True, "12", 1.5])
def test_T_E17_01_line_must_be_a_positive_integer_in_range(line: object) -> None:
    with pytest.raises(ValidationError):
        ValidationFinding.model_validate(_finding(line=line))


@pytest.mark.parametrize("severity", ["fatal", "ERROR", "", None])
def test_T_E17_01_severity_is_a_closed_set(severity: object) -> None:
    with pytest.raises(ValidationError):
        ValidationFinding.model_validate(_finding(severity=severity))


@pytest.mark.parametrize("retryable", ["yes", 1, None])
def test_T_E17_01_retryable_is_a_strict_boolean(retryable: object) -> None:
    with pytest.raises(ValidationError):
        ValidationFinding.model_validate(_finding(retryable=retryable))


@pytest.mark.parametrize(
    "field, value",
    [
        ("finding_code", 'resource "aws_instance" {'),
        ("finding_code", "Unknown_Argument"),
        ("message_code", "argument not in schema"),
        ("message_code", "ami = ami-123"),
        ("rule_id", "TF 001"),
        ("rule_id", "1-TF"),
        ("rule_id", "x" * 65),
    ],
)
def test_T_E17_01_codes_are_short_identifiers_not_text(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        ValidationFinding.model_validate(_finding(**{field: value}))


@pytest.mark.parametrize(
    "field, value",
    [
        ("rule_id", FAKE_AWS_KEY_SHAPE),
        ("rule_id", FAKE_GITHUB_TOKEN_SHAPE),
        ("finding_code", FAKE_GITHUB_TOKEN_SHAPE.lower()),
        ("path", "creds/" + FAKE_AWS_KEY_SHAPE + ".tf"),
    ],
)
def test_T_E17_02_secret_looking_values_are_refused_in_every_string_field(field: str, value: str) -> None:
    with pytest.raises(ValidationError) as excinfo:
        ValidationFinding.model_validate(_finding(**{field: value}))

    # The refusal names the problem but never echoes the matched value.
    assert FAKE_AWS_KEY_SHAPE not in str(excinfo.value)
    assert FAKE_GITHUB_TOKEN_SHAPE not in str(excinfo.value)


def test_T_E17_02_sanitiser_keeps_valid_findings_in_order() -> None:
    raw = [_finding(rule_id="TF-001"), _finding(rule_id="TF-002", line=None)]

    feedback = sanitize_findings(raw)

    assert isinstance(feedback, ValidationFeedback)
    assert [item.rule_id for item in feedback.findings] == ["TF-001", "TF-002"]
    assert feedback.dropped_count == 0


def test_T_E17_02_sanitiser_handles_an_empty_list() -> None:
    feedback = sanitize_findings([])

    assert feedback.findings == []
    assert feedback.dropped_count == 0


def test_T_E17_02_sanitiser_discards_raw_content_and_extra_keys() -> None:
    raw = _finding(
        content='resource "aws_instance" "web" { ami = "ami-0123456789" }',
        expression="var.instance_type",
        default="t3.large",
        snippet="secret = 1",
        message="free text describing the problem",
    )

    feedback = sanitize_findings([raw])
    dumped = json.dumps(feedback.model_dump())

    assert feedback.dropped_count == 0
    assert len(feedback.findings) == 1
    for leaked in ("aws_instance", "ami-0123456789", "var.instance_type", "t3.large", "secret = 1", "free text"):
        assert leaked not in dumped


def test_T_E17_02_sanitiser_drops_absolute_and_escaping_paths() -> None:
    raw = [
        _finding(path="/home/runner/work/main.tf"),
        _finding(path="C:\\repo\\main.tf"),
        _finding(path="../../etc/shadow"),
        _finding(path="modules/network/main.tf"),
    ]

    feedback = sanitize_findings(raw)

    assert [item.path for item in feedback.findings] == ["modules/network/main.tf"]
    assert feedback.dropped_count == 3


def test_T_E17_02_sanitiser_drops_secret_looking_items_and_counts_them() -> None:
    raw = [_finding(rule_id=FAKE_AWS_KEY_SHAPE), _finding(rule_id="TF-009")]

    feedback = sanitize_findings(raw)

    assert [item.rule_id for item in feedback.findings] == ["TF-009"]
    assert feedback.dropped_count == 1


def test_T_E17_02_sanitiser_does_not_coerce_types() -> None:
    raw = [_finding(line="12"), _finding(retryable="true"), _finding(line=True)]

    feedback = sanitize_findings(raw)

    assert feedback.findings == []
    assert feedback.dropped_count == 3


def test_T_E17_02_sanitiser_refuses_items_that_are_not_mappings_or_lack_fields() -> None:
    incomplete = _finding()
    del incomplete["rule_id"]
    raw: list[object] = ["resource text", None, 42, incomplete, _finding()]

    feedback = sanitize_findings(raw)

    assert len(feedback.findings) == 1
    assert feedback.dropped_count == 4


def test_T_E17_02_sanitiser_caps_the_number_of_findings() -> None:
    raw = [_finding(rule_id=f"TF-{index:03d}") for index in range(MAX_FINDINGS + 50)]

    feedback = sanitize_findings(raw)

    assert len(feedback.findings) == MAX_FINDINGS
    assert feedback.dropped_count == 50


def test_T_E17_02_feedback_model_refuses_extra_fields() -> None:
    with pytest.raises(ValidationError):
        ValidationFeedback.model_validate({"findings": [], "dropped_count": 0, "raw": "x"})
