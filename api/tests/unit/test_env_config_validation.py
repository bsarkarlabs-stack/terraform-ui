"""Unit tests for environment configuration validation (phase 02f, F.9; design section 12).

Fixtures are placeholders only. Secret-shaped strings are built by concatenation so that no credential pattern
appears literally in this file. The account ID 123456789012 is used in tests only.
"""

from __future__ import annotations

from typing import Any

from app.domain.env_config_validation import (
    RULE_ACCOUNT_ID,
    RULE_ARN,
    RULE_BACKEND,
    RULE_ENVIRONMENT,
    RULE_NAME_SECRET,
    RULE_SECRET_CONFLICT,
    RULE_SECRET_REF,
    RULE_STATE_OR_PLAN,
    RULE_VALUE_SECRET,
    RULE_VAR_MISSING,
    RULE_VAR_NOT_ALLOWED,
    RULE_VAR_TYPE,
    RULE_VAR_UNKNOWN,
    EnvFinding,
    ModuleVariable,
    validate_env_config,
)

# Built at run time so the source holds no literal credential pattern.
FAKE_AKIA = "AK" + "IA" + "0" * 16
FAKE_GH_TOKEN = "gh" + "p_" + "0" * 36
FAKE_PEM_HEADER = "-----" + "BEGIN RSA " + "PRIVATE KEY" + "-----"
FAKE_ASSIGNMENT = "password=FAKE_TOKEN_FOR_TEST"
ACCOUNT_ID = "123456789012"

VARIABLES = (
    ModuleVariable(name="subnet_cidr", type_expr="string", required=True),
    ModuleVariable(name="instance_count", type_expr="number", required=False),
    ModuleVariable(name="enable_logging", type_expr="bool", required=False),
    ModuleVariable(name="tags_list", type_expr="list(string)", required=False),
    ModuleVariable(name="labels", type_expr="map(string)", required=False),
    ModuleVariable(name="settings", type_expr="object({name=string})", required=False),
    ModuleVariable(name="db_password", type_expr="string", required=False),
    ModuleVariable(name="vpc_name", type_expr="string", required=False),
    ModuleVariable(name="note", type_expr="string", required=False),
    ModuleVariable(name="zones", type_expr="tuple([string])", required=False),
)


def _run(
    values: dict[str, Any] | None = None,
    *,
    environment: str = "uat",
    secret_refs: dict[str, str] | None = None,
    backend_ref: str | None = "uat-state",
    allowed: list[str] | None = None,
    variables: tuple[ModuleVariable, ...] = VARIABLES,
) -> list[EnvFinding]:
    base: dict[str, Any] = {"subnet_cidr": "10.0.0.0/24"} if values is None else values
    return validate_env_config(
        environment=environment,
        module_variables=variables,
        values=base,
        secret_refs=secret_refs or {},
        backend_ref=backend_ref,
        allowed_variables=allowed,
    )


def _rules(findings: list[EnvFinding]) -> list[tuple[str, str]]:
    return [(finding.rule, finding.subject) for finding in findings]


def test_valid_complete_configuration_passes() -> None:
    values = {"subnet_cidr": "10.0.0.0/24", "instance_count": 2, "enable_logging": True, "labels": {"team": "platform"}}
    assert _run(values, secret_refs={"db_password": "uat-db-password"}) == []


def test_T_F9_01_unknown_variable_for_environment_refused() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24", "extra_flag": "on"})
    assert _rules(findings) == [(RULE_VAR_UNKNOWN, "extra_flag")]


def test_T_F9_01_variable_outside_environment_allowlist_refused() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24", "vpc_name": "ops"}, allowed=["subnet_cidr"])
    assert _rules(findings) == [(RULE_VAR_NOT_ALLOWED, "vpc_name")]


def test_T_F9_02_secret_looking_value_refused_and_value_absent() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24", "vpc_name": FAKE_AKIA})
    assert _rules(findings) == [(RULE_VALUE_SECRET, "vpc_name")]
    rendered = repr(findings) + " ".join(finding.message for finding in findings)
    assert FAKE_AKIA not in rendered


def test_T_F9_02_secret_named_variable_with_literal_value_refused_and_value_absent() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24", "db_password": "FAKE_TOKEN_FOR_TEST"})
    assert _rules(findings) == [(RULE_NAME_SECRET, "db_password")]
    assert "FAKE_TOKEN_FOR_TEST" not in repr(findings)


def test_T_F9_02_credential_assignment_inside_text_refused() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24", "note": FAKE_ASSIGNMENT})
    assert _rules(findings) == [(RULE_VALUE_SECRET, "note")]
    assert "FAKE_TOKEN_FOR_TEST" not in repr(findings)


def test_T_F9_02_token_and_private_key_shapes_refused() -> None:
    for shape in (FAKE_GH_TOKEN, FAKE_PEM_HEADER, "Bearer " + "A" * 20):
        findings = _run({"subnet_cidr": "10.0.0.0/24", "note": shape})
        assert _rules(findings) == [(RULE_VALUE_SECRET, "note")]
        assert shape not in repr(findings)


def test_T_F9_02_secret_shaped_key_of_unknown_variable_is_withheld() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24", FAKE_AKIA: "x"})
    assert _rules(findings) == [(RULE_VAR_UNKNOWN, "(name withheld)")]
    assert FAKE_AKIA not in repr(findings)


def test_T_F9_03_secret_reference_by_name_accepted() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24"}, secret_refs={"db_password": "uat-db-password"})
    assert findings == []


def test_T_F9_03_secret_reference_with_invalid_name_refused() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24"}, secret_refs={"db_password": "UAT Database Password"})
    assert _rules(findings) == [(RULE_SECRET_REF, "db_password")]


def test_secret_reference_shaped_like_a_key_is_refused_without_echo() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24"}, secret_refs={"db_password": FAKE_AKIA})
    assert (RULE_VALUE_SECRET, "db_password") in _rules(findings)
    assert FAKE_AKIA not in repr(findings)


def test_literal_value_and_secret_reference_for_same_variable_conflict() -> None:
    findings = _run(
        {"subnet_cidr": "10.0.0.0/24", "db_password": "uat-db-password"}, secret_refs={"db_password": "uat-db"}
    )
    assert (RULE_SECRET_CONFLICT, "db_password") in _rules(findings)


def test_account_id_in_string_value_refused() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24", "vpc_name": ACCOUNT_ID})
    assert _rules(findings) == [(RULE_ACCOUNT_ID, "vpc_name")]
    assert ACCOUNT_ID not in repr(findings)


def test_account_id_as_number_refused_and_type_still_checked() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24", "instance_count": int(ACCOUNT_ID)})
    assert _rules(findings) == [(RULE_ACCOUNT_ID, "instance_count")]


def test_eleven_and_thirteen_digit_numbers_are_not_account_ids() -> None:
    for number in ("12345678901", "1234567890123", "vpc-1234567890123x"):
        assert _run({"subnet_cidr": "10.0.0.0/24", "vpc_name": number}) == []


def test_arn_with_account_id_refused() -> None:
    arn = "arn:aws:iam::" + ACCOUNT_ID + ":role/placeholder-role"
    findings = _run({"subnet_cidr": "10.0.0.0/24", "vpc_name": arn})
    assert _rules(findings) == [(RULE_ACCOUNT_ID, "vpc_name"), (RULE_ARN, "vpc_name")]
    assert ACCOUNT_ID not in repr(findings)


def test_arn_without_account_id_is_also_refused() -> None:
    findings = _run({"subnet_cidr": "10.0.0.0/24", "vpc_name": "arn:aws:iam::aws:policy/placeholder"})
    assert _rules(findings) == [(RULE_ARN, "vpc_name")]


def test_state_document_refused() -> None:
    state = {"subnet_cidr": "10.0.0.0/24", "lineage": "placeholder", "serial": 3}
    assert (RULE_STATE_OR_PLAN, "values") in _rules(_run(state))


def test_plan_document_in_string_value_refused() -> None:
    plan_text = '{"format_version": "1.2", "planned_values": {}}'
    findings = _run({"subnet_cidr": "10.0.0.0/24", "note": plan_text})
    assert _rules(findings) == [(RULE_STATE_OR_PLAN, "values")]
    assert "planned_values" not in repr(findings)


def test_type_mismatch_refused() -> None:
    findings = _run(
        {
            "subnet_cidr": "10.0.0.0/24",
            "instance_count": "two",
            "enable_logging": "true",
            "tags_list": ["a", 1],
            "labels": ["not", "a", "map"],
            "settings": "not-an-object",
        }
    )
    assert _rules(findings) == [
        (RULE_VAR_TYPE, "enable_logging"),
        (RULE_VAR_TYPE, "instance_count"),
        (RULE_VAR_TYPE, "labels"),
        (RULE_VAR_TYPE, "settings"),
        (RULE_VAR_TYPE, "tags_list"),
    ]


def test_bool_is_not_a_number_and_number_is_not_a_string() -> None:
    findings = _run({"subnet_cidr": 10, "instance_count": True})
    assert _rules(findings) == [(RULE_VAR_TYPE, "instance_count"), (RULE_VAR_TYPE, "subnet_cidr")]


def test_tuple_and_object_shapes_accepted() -> None:
    values = {"subnet_cidr": "10.0.0.0/24", "zones": ["a", "b"], "settings": {"name": "x"}}
    assert _run(values) == []


def test_unsupported_declared_type_fails_closed() -> None:
    variables = (ModuleVariable(name="opt", type_expr="optional(string)", required=False),)
    findings = _run({"opt": "x"}, variables=variables)
    assert _rules(findings) == [(RULE_VAR_TYPE, "opt")]


def test_required_variable_without_value_or_reference_is_missing() -> None:
    findings = _run({})
    assert _rules(findings) == [(RULE_VAR_MISSING, "subnet_cidr")]


def test_required_variable_with_null_value_is_missing() -> None:
    findings = _run({"subnet_cidr": None})
    assert _rules(findings) == [(RULE_VAR_MISSING, "subnet_cidr")]


def test_required_variable_satisfied_by_secret_reference_only() -> None:
    variables = (ModuleVariable(name="db_password", type_expr="string", required=True),)
    assert _run({}, secret_refs={"db_password": "uat-db-password"}, variables=variables) == []


def test_required_variable_outside_allowlist_is_not_reported_missing() -> None:
    assert _run({}, allowed=["instance_count"]) == []


def test_unknown_environment_refused() -> None:
    assert _rules(_run(environment="sandbox")) == [(RULE_ENVIRONMENT, "environment")]


def test_each_listed_environment_accepted() -> None:
    for environment in ("uat", "staging", "production", "other"):
        assert _run(environment=environment) == []


def test_backend_reference_must_be_a_name() -> None:
    assert _rules(_run(backend_ref=None)) == [(RULE_BACKEND, "backend_ref")]
    assert _rules(_run(backend_ref="")) == [(RULE_BACKEND, "backend_ref")]
    assert _rules(_run(backend_ref="s3://placeholder-bucket/uat")) == [(RULE_BACKEND, "backend_ref")]
    assert _run(backend_ref="uat-state") == []


def test_backend_reference_with_account_id_refused() -> None:
    findings = _run(backend_ref="state-" + ACCOUNT_ID)
    assert _rules(findings) == [(RULE_ACCOUNT_ID, "backend_ref")]


def test_findings_are_short_and_never_echo_the_value() -> None:
    value = FAKE_AKIA
    findings = _run(
        {"subnet_cidr": value, "db_password": FAKE_ASSIGNMENT, "vpc_name": ACCOUNT_ID, "extra": FAKE_PEM_HEADER},
        secret_refs={"note": "bad name"},
    )
    assert findings
    for finding in findings:
        assert len(finding.message) <= 200
        for secret in (value, FAKE_ASSIGNMENT, ACCOUNT_ID, FAKE_PEM_HEADER):
            assert secret not in finding.message
            assert secret not in finding.subject
