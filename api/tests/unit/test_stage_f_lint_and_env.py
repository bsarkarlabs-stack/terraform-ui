"""Stage F lint and scanner baseline (phase 02f, F.8) and environment configuration without secrets (F.9).

T-F8-01 to T-F8-03 test app/domain/iac_lint_scan.py. T-F9-01 to T-F9-03 test app/domain/env_config_validation.py.
Fake secrets and account IDs are built at run time.
"""

from __future__ import annotations

from app.domain.env_config_validation import (
    RULE_NAME_SECRET,
    RULE_VALUE_SECRET,
    RULE_VAR_NOT_ALLOWED,
    RULE_VAR_UNKNOWN,
    ModuleVariable,
    validate_env_config,
)
from app.domain.iac_lint_scan import (
    CHECK_TFLINT,
    CHECK_TRIVY,
    ScannerFinding,
    ScanSnapshot,
    blocking_findings,
    build_snapshot,
)
from app.domain.iac_static_checks import ChangedFile

STACK = "stacks/uat/network"
MAIN = f"{STACK}/main.tf"
FAKE_AWS_KEY = "AKIA" + "0123456789ABCDEF"

BASE_MAIN = """
resource "aws_vpc" "main" {
  cidr_block = "10.0.0.0/16"
}

resource "aws_subnet" "app" {
  vpc_id     = aws_vpc.main.id
  cidr_block = "10.0.1.0/24"
}
"""

CANDIDATE_MAIN = BASE_MAIN.replace('"10.0.1.0/24"', '"10.0.2.0/24"')
CANDIDATE_WITH_NEW_BLOCK = BASE_MAIN + """
resource "aws_instance" "new" {
  instance_type = "t3.micro"
}
"""


def _snapshot(text: str, findings: list[ScannerFinding]) -> ScanSnapshot:
    return build_snapshot([ChangedFile(MAIN, text)], findings)


def test_T_F8_01_tflint_violation_in_new_block_returns_structured_error() -> None:
    base = _snapshot(BASE_MAIN, [])
    candidate = _snapshot(
        CANDIDATE_WITH_NEW_BLOCK,
        [ScannerFinding(CHECK_TFLINT, "aws_instance_invalid_type", MAIN, "aws_instance.new", 9)],
    )

    blocking = blocking_findings(base, candidate)

    assert len(blocking) == 1
    finding = blocking[0]
    assert (finding.check, finding.code, finding.address, finding.file, finding.line) == (
        CHECK_TFLINT,
        "aws_instance_invalid_type",
        "aws_instance.new",
        MAIN,
        9,
    )
    assert "instance_type" not in finding.message


def test_T_F8_02_scanner_finding_in_untouched_existing_block_not_reported() -> None:
    finding = ScannerFinding(CHECK_TRIVY, "AVD-AWS-0001", MAIN, "aws_vpc.main", 2)
    base = _snapshot(BASE_MAIN, [finding])
    # The subnet block changes, the VPC block does not; the VPC finding is old and untouched.
    candidate = _snapshot(CANDIDATE_MAIN, [finding])

    assert blocking_findings(base, candidate) == []


def test_T_F8_03_new_scanner_finding_in_changed_block_reported() -> None:
    base = _snapshot(BASE_MAIN, [])
    candidate = _snapshot(
        CANDIDATE_MAIN,
        [ScannerFinding(CHECK_TRIVY, "AVD-AWS-0009", MAIN, "aws_subnet.app", 7)],
    )

    blocking = blocking_findings(base, candidate)

    assert [(item.check, item.code, item.address) for item in blocking] == [
        (CHECK_TRIVY, "AVD-AWS-0009", "aws_subnet.app")
    ]


ENV_VARIABLES = [
    ModuleVariable(name="subnet_cidr", type_expr="string", required=True),
    ModuleVariable(name="environment_name", type_expr="string", required=False),
    ModuleVariable(name="description", type_expr="string", required=False),
    ModuleVariable(name="db_password", type_expr="string", required=True),
]


def test_T_F9_01_unknown_variable_for_environment_refused() -> None:
    findings = validate_env_config(
        environment="uat",
        module_variables=ENV_VARIABLES,
        values={"subnet_cidr": "10.0.1.0/24", "unknown_flag": "true"},
        secret_refs={"db_password": "uat-db-password"},
        backend_ref="uat-network",
    )
    not_allowed = validate_env_config(
        environment="uat",
        module_variables=ENV_VARIABLES,
        values={"subnet_cidr": "10.0.1.0/24", "environment_name": "uat"},
        secret_refs={"db_password": "uat-db-password"},
        backend_ref="uat-network",
        allowed_variables=["subnet_cidr", "db_password"],
    )

    assert [(item.rule, item.subject) for item in findings] == [(RULE_VAR_UNKNOWN, "unknown_flag")]
    assert [(item.rule, item.subject) for item in not_allowed] == [(RULE_VAR_NOT_ALLOWED, "environment_name")]


def test_T_F9_02_secret_looking_value_refused_and_value_absent_from_findings() -> None:
    literal_secret = FAKE_AWS_KEY
    findings = validate_env_config(
        environment="uat",
        module_variables=ENV_VARIABLES,
        values={"subnet_cidr": "10.0.1.0/24", "description": literal_secret},
        secret_refs={"db_password": "uat-db-password"},
        backend_ref="uat-network",
    )
    named = validate_env_config(
        environment="uat",
        module_variables=ENV_VARIABLES,
        values={"subnet_cidr": "10.0.1.0/24", "db_password": "placeholder-literal"},
        secret_refs={},
        backend_ref="uat-network",
    )

    assert RULE_VALUE_SECRET in [item.rule for item in findings]
    assert RULE_NAME_SECRET in [item.rule for item in named]
    rendered = repr(findings) + repr(named)
    assert literal_secret not in rendered
    assert "placeholder-literal" not in rendered


def test_T_F9_03_secret_reference_by_name_accepted() -> None:
    findings = validate_env_config(
        environment="uat",
        module_variables=ENV_VARIABLES,
        values={"subnet_cidr": "10.0.1.0/24"},
        secret_refs={"db_password": "uat-db-password"},
        backend_ref="uat-network",
    )

    assert findings == []
