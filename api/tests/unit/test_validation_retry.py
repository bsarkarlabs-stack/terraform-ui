"""Unit tests for the validation error model and retry decision (F10-1, F10-2). No I/O, no network."""

from __future__ import annotations

import dataclasses
import inspect

import pytest

from app.domain.validation_retry import (
    RetryDecision,
    RetryOutcome,
    RetryReason,
    ValidationFinding,
    ValidationModelError,
    decide_retry,
)


def _finding(**overrides: object) -> ValidationFinding:
    values: dict[str, object] = {
        "code": "fmt_diff",
        "field": "modules/vpc/main.tf",
        "reason": "format_mismatch",
        "retryable": True,
    }
    values.update(overrides)
    return ValidationFinding(**values)  # type: ignore[arg-type]


def test_T_F10_01_finding_shape_has_only_identifiers() -> None:
    finding = _finding()

    assert finding.to_dict() == {
        "code": "fmt_diff",
        "field": "modules/vpc/main.tf",
        "reason": "format_mismatch",
        "retryable": True,
    }
    assert [f.name for f in dataclasses.fields(ValidationFinding)] == ["code", "field", "reason", "retryable"]
    assert not hasattr(finding, "message")


def test_T_F10_01_finding_is_immutable() -> None:
    finding = _finding()

    with pytest.raises(dataclasses.FrozenInstanceError):
        finding.code = "other"  # type: ignore[misc]


@pytest.mark.parametrize("field", ["main.tf", "modules/vpc/main.tf", "a-b_c/d.e.tf"])
def test_T_F10_01_accepts_stack_relative_field(field: str) -> None:
    assert _finding(field=field).field == field


@pytest.mark.parametrize(
    "field",
    [
        "",
        "/etc/passwd",
        "../outside.tf",
        "modules/../../outside.tf",
        "./main.tf",
        ".",
        "..",
        "modules//main.tf",
        "modules/",
        "C:main.tf",
        "modules\\main.tf",
        'main.tf\nresource "x" "y" {}',
        "resource.aws_s3_bucket.main[0]",
        "a b.tf",
        "x" * 201,
    ],
)
def test_T_F10_01_refuses_paths_outside_stack_and_raw_content(field: str) -> None:
    with pytest.raises(ValidationModelError):
        _finding(field=field)


@pytest.mark.parametrize("code", ["", "Fmt", "1check", "check name", "x" * 65])
def test_T_F10_01_refuses_bad_code(code: str) -> None:
    with pytest.raises(ValidationModelError):
        _finding(code=code)


@pytest.mark.parametrize("reason", ["", "Format Mismatch", "reason=secret", "x" * 65])
def test_T_F10_01_refuses_bad_reason(reason: str) -> None:
    with pytest.raises(ValidationModelError):
        _finding(reason=reason)


def test_T_F10_01_retryable_must_be_boolean() -> None:
    with pytest.raises(ValidationModelError):
        _finding(retryable=1)


def test_T_F10_02_max_attempts_has_no_default() -> None:
    parameter = inspect.signature(decide_retry).parameters["max_attempts"]

    assert parameter.default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        decide_retry(attempts=0)  # type: ignore[call-arg]


@pytest.mark.parametrize("limit", [1, 5, 17])
def test_T_F10_02_continues_below_the_supplied_limit(limit: int) -> None:
    for attempts in range(limit):
        assert decide_retry(attempts=attempts, max_attempts=limit) == RetryDecision(RetryOutcome.CONTINUE, None)


@pytest.mark.parametrize("limit", [1, 5, 17])
def test_T_F10_02_attempt_at_or_beyond_the_limit_fails_with_retry_limit(limit: int) -> None:
    expected = RetryDecision(RetryOutcome.FAILED, RetryReason.RETRY_LIMIT)

    assert decide_retry(attempts=limit, max_attempts=limit) == expected
    assert decide_retry(attempts=limit + 1, max_attempts=limit) == expected


def test_T_F10_02_retry_reason_value_is_retry_limit() -> None:
    assert RetryReason.RETRY_LIMIT.value == "retry_limit"


@pytest.mark.parametrize("max_attempts", [0, -1, True, 2.0, "5"])
def test_T_F10_02_refuses_invalid_max_attempts(max_attempts: object) -> None:
    with pytest.raises(ValidationModelError):
        decide_retry(attempts=0, max_attempts=max_attempts)  # type: ignore[arg-type]


@pytest.mark.parametrize("attempts", [-1, True, 0.5, "1"])
def test_T_F10_02_refuses_invalid_attempts(attempts: object) -> None:
    with pytest.raises(ValidationModelError):
        decide_retry(attempts=attempts, max_attempts=5)  # type: ignore[arg-type]
