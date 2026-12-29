"""Unit tests for the lint and scanner baseline comparison (phase 02f, F.8). Pure functions: no subprocess, no network.

tflint and trivy are never run here; their output is modelled as parsed ScannerFinding records. Fake identifiers are
built at run time, so no account ID, ARN or key-shaped literal sits in this source file.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.domain.iac_lint_scan import (
    CHECK_TFLINT,
    CHECK_TRIVY,
    LintFinding,
    ScannerFinding,
    ScanSnapshot,
    block_digests,
    blocking_findings,
    build_snapshot,
)
from app.domain.iac_static_checks import ChangedFile

STACK_FILE = "stacks/uat/network/main.tf"
FAKE_KEY = "AKIA" + "Z" * 16
FAKE_TOKEN = "token-" + "Q" * 12

BASE_DB_ONLY = """
resource "aws_subnet" "db" {
  vpc_id     = var.vpc_id
  cidr_block = "10.0.2.0/24"
}
"""

BASE_TWO_BLOCKS = (
    BASE_DB_ONLY
    + """
resource "aws_subnet" "app" {
  vpc_id     = var.vpc_id
  cidr_block = "10.0.1.0/24"
}
"""
)


def _files(text: str, path: str = STACK_FILE) -> list[ChangedFile]:
    return [ChangedFile(path=path, text=text)]


def _finding(
    check: str = CHECK_TRIVY,
    code: str = "AVD-AWS-0107",
    address: str = "aws_subnet.db",
    path: str = STACK_FILE,
    line: int = 2,
) -> ScannerFinding:
    return ScannerFinding(check=check, code=code, path=path, address=address, line=line)


def _snap(text: str, *findings: ScannerFinding) -> ScanSnapshot:
    return build_snapshot(_files(text), findings)


def test_T_F8_01_tflint_violation_in_new_block_is_a_structured_error() -> None:
    base = _snap(BASE_DB_ONLY)
    candidate = _snap(
        BASE_TWO_BLOCKS,
        _finding(check=CHECK_TFLINT, code="aws_subnet_invalid_cidr", address="aws_subnet.app", line=7),
    )

    blocking = blocking_findings(base, candidate)

    assert len(blocking) == 1
    finding = blocking[0]
    assert isinstance(finding, LintFinding)
    assert finding.check == CHECK_TFLINT
    assert finding.code == "aws_subnet_invalid_cidr"
    assert finding.address == "aws_subnet.app"
    assert finding.file == STACK_FILE
    assert finding.line == 7
    assert finding.message == "tflint violation that is new, or sits in a block this change modified."


def test_T_F8_02_finding_in_existing_untouched_block_is_not_reported() -> None:
    base = _snap(BASE_DB_ONLY, _finding(address="aws_subnet.db"))
    candidate = _snap(BASE_TWO_BLOCKS, _finding(address="aws_subnet.db"))

    assert blocking_findings(base, candidate) == []


def test_T_F8_03_new_finding_in_changed_block_is_reported() -> None:
    changed_db = BASE_DB_ONLY.replace("10.0.2.0/24", "10.0.3.0/24")
    base = _snap(BASE_DB_ONLY)
    candidate = _snap(changed_db, _finding(address="aws_subnet.db"))

    blocking = blocking_findings(base, candidate)

    assert [(item.check, item.code, item.address, item.line) for item in blocking] == [
        (CHECK_TRIVY, "AVD-AWS-0107", "aws_subnet.db", 2)
    ]


def test_existing_finding_in_a_block_the_change_modified_is_reported() -> None:
    # F8-2: "the resource block changed" counts even when the rule was already on the base commit.
    changed_db = BASE_DB_ONLY.replace("10.0.2.0/24", "10.0.3.0/24")
    base = _snap(BASE_DB_ONLY, _finding(address="aws_subnet.db"))
    candidate = _snap(changed_db, _finding(address="aws_subnet.db"))

    assert len(blocking_findings(base, candidate)) == 1


def test_formatting_and_comment_changes_do_not_count_as_a_block_change() -> None:
    reformatted = """
# a comment that changes nothing
resource "aws_subnet" "db" {


  vpc_id = var.vpc_id
  cidr_block   = "10.0.2.0/24"
}
"""
    base = _snap(BASE_DB_ONLY, _finding(address="aws_subnet.db"))
    candidate = _snap(reformatted, _finding(address="aws_subnet.db"))

    assert block_digests(_files(reformatted)) == block_digests(_files(BASE_DB_ONLY))
    assert blocking_findings(base, candidate) == []


def test_new_rule_on_an_untouched_block_is_reported() -> None:
    base = _snap(BASE_DB_ONLY)
    candidate = _snap(BASE_DB_ONLY, _finding(code="AVD-AWS-0009", address="aws_subnet.db"))

    blocking = blocking_findings(base, candidate)

    assert [(item.code, item.address) for item in blocking] == [("AVD-AWS-0009", "aws_subnet.db")]


def test_same_rule_on_a_new_block_is_reported_even_when_another_block_has_it() -> None:
    base = _snap(BASE_DB_ONLY, _finding(address="aws_subnet.db"))
    candidate = _snap(BASE_TWO_BLOCKS, _finding(address="aws_subnet.db"), _finding(address="aws_subnet.app"))

    assert [item.address for item in blocking_findings(base, candidate)] == ["aws_subnet.app"]


def test_file_level_finding_is_compared_by_check_code_and_path() -> None:
    file_level = _finding(address="", line=0)
    base = _snap(BASE_DB_ONLY, file_level)

    assert blocking_findings(base, _snap(BASE_DB_ONLY, file_level)) == []

    other_code = _finding(code="AVD-AWS-0999", address="", line=0)
    blocking = blocking_findings(base, _snap(BASE_DB_ONLY, file_level, other_code))
    assert [(item.code, item.line) for item in blocking] == [("AVD-AWS-0999", 0)]


def test_moved_unchanged_block_keeps_its_existing_finding_suppressed() -> None:
    base = _snap(BASE_DB_ONLY, _finding(address="aws_subnet.db", path=STACK_FILE))
    moved = build_snapshot(
        [ChangedFile(path=f"{STACK_FILE}.moved.tf", text=BASE_DB_ONLY)],
        [_finding(address="aws_subnet.db", path=f"{STACK_FILE}.moved.tf")],
    )

    assert blocking_findings(base, moved) == []


def test_data_blocks_get_their_own_address() -> None:
    text = 'data "aws_vpc" "main" {\n  id = "vpc-0000test"\n}\n'
    digests = block_digests(_files(text))

    assert set(digests) == {"data.aws_vpc.main"}


def test_block_digest_changes_when_content_changes_and_keeps_no_value_text() -> None:
    value = "cidr-" + "7" * 6
    before = block_digests(_files(BASE_DB_ONLY))
    after = block_digests(_files(BASE_DB_ONLY.replace("10.0.2.0/24", value)))

    assert before["aws_subnet.db"] != after["aws_subnet.db"]
    assert value not in after["aws_subnet.db"]


def test_output_carries_no_attribute_values() -> None:
    text = BASE_DB_ONLY.replace("vpc_id     = var.vpc_id", f'vpc_id     = "{FAKE_TOKEN}"')
    base = _snap(BASE_DB_ONLY)
    candidate = _snap(text, _finding(address="aws_subnet.db"))

    blocking = blocking_findings(base, candidate)

    assert len(blocking) == 1
    assert FAKE_TOKEN not in repr(blocking)
    assert FAKE_TOKEN not in repr(candidate.block_digests)


def test_unknown_scanner_is_refused_so_only_one_scanner_runs() -> None:
    for check in ("checkov", "trivy", ""):
        with pytest.raises(ValueError, match="unknown check"):
            build_snapshot(_files(BASE_DB_ONLY), [_finding(check=check)])


def test_malformed_rule_code_is_refused_without_echoing_it() -> None:
    bad = _finding(code=f"rule {FAKE_KEY}")

    with pytest.raises(ValueError) as refused:
        build_snapshot(_files(BASE_DB_ONLY), [bad])

    assert FAKE_KEY not in str(refused.value)


def test_malformed_address_is_refused() -> None:
    with pytest.raises(ValueError, match="Terraform address"):
        build_snapshot(_files(BASE_DB_ONLY), [_finding(address="aws_subnet.app\nmalicious")])


@pytest.mark.parametrize("path", ["/etc/main.tf", "stacks/../main.tf", "stacks\\main.tf", ""])
def test_finding_path_must_be_clean_and_relative(path: str) -> None:
    with pytest.raises(ValueError, match="clean relative repository path"):
        build_snapshot(_files(BASE_DB_ONLY), [_finding(path=path)])


def test_unparseable_stack_file_is_refused_without_echoing_source() -> None:
    broken = f'resource "aws_subnet" "db" {{\n  token = "{FAKE_KEY}"\n'

    with pytest.raises(ValueError, match="does not parse as HCL") as refused:
        block_digests(_files(broken))

    assert FAKE_KEY not in str(refused.value)


def test_findings_are_sorted_deterministically() -> None:
    base = _snap(BASE_DB_ONLY)
    candidate = _snap(
        BASE_TWO_BLOCKS,
        _finding(code="zeta", address="aws_subnet.app", line=9),
        _finding(code="alpha", address="aws_subnet.app", line=3),
        _finding(code="beta", address="aws_subnet.db", line=2),
    )

    blocking = blocking_findings(base, candidate)

    assert [(item.line, item.code) for item in blocking] == [(2, "beta"), (3, "alpha"), (9, "zeta")]


def test_module_imports_no_process_network_or_cloud_client() -> None:
    source = Path(__file__).resolve().parents[2] / "app" / "domain" / "iac_lint_scan.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])

    forbidden = {"subprocess", "shutil", "socket", "http", "urllib", "requests", "boto3", "botocore", "os"}
    assert imported.isdisjoint(forbidden), imported & forbidden
