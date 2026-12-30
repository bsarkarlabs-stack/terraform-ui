"""Stage F static checks before any `terraform init` (phase 02f, F.1): T-F1-01 to T-F1-07.

Pure domain tests against app/domain/iac_static_checks.py. Fake secrets and account IDs are built at run time so that
no secret-shaped literal sits in this source file.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

import pytest

from app.domain.iac_static_checks import (
    MAX_FILE_BYTES,
    RULE_FILE_SIZE,
    RULE_LOCAL_EXEC,
    RULE_PATH_OUTSIDE,
    RULE_PROVIDER,
    RULE_SECRET,
    RULE_SYMLINK,
    ChangedFile,
    check_stack_files,
    symlink_findings,
)

STACK = "stacks/uat/network"
FAKE_AWS_KEY = "AKIA" + "0123456789ABCDEF"

VALID_SUBNET = """
resource "aws_subnet" "app" {
  vpc_id     = data.aws_vpc.main.id
  cidr_block = "10.0.1.0/24"
}
"""


def test_T_F1_01_valid_subnet_change_passes() -> None:
    findings = check_stack_files(STACK, [ChangedFile(f"{STACK}/main.tf", VALID_SUBNET)])

    assert findings == []


def test_T_F1_02_provider_block_rejected() -> None:
    text = 'provider "aws" {\n  region = "eu-west-1"\n}\n'

    findings = check_stack_files(STACK, [ChangedFile(f"{STACK}/main.tf", text)])

    assert [finding.rule for finding in findings] == [RULE_PROVIDER]
    assert findings[0].line == 1


def test_T_F1_03_path_outside_stack_rejected() -> None:
    outside = "stacks/uat/other/main.tf"

    findings = check_stack_files(STACK, [ChangedFile(outside, VALID_SUBNET)])

    assert any(finding.rule == RULE_PATH_OUTSIDE and finding.path == outside for finding in findings)


def test_T_F1_04_local_exec_rejected() -> None:
    text = """
resource "null_resource" "bootstrap" {
  provisioner "local-exec" {
    command = "echo hello"
  }
}
"""

    findings = check_stack_files(STACK, [ChangedFile(f"{STACK}/main.tf", text)])

    assert any(finding.rule == RULE_LOCAL_EXEC for finding in findings)


def test_T_F1_05_oversize_diff_rejected_without_parsing() -> None:
    oversize = "#" * (MAX_FILE_BYTES + 1)

    findings = check_stack_files(STACK, [ChangedFile(f"{STACK}/main.tf", oversize)])

    assert [finding.rule for finding in findings] == [RULE_FILE_SIZE]
    assert findings[0].line == 0


def test_T_F1_06_symlink_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rel = f"{STACK}/main.tf"
    link_path = tmp_path / rel
    link_path.parent.mkdir(parents=True)
    link_path.write_text("", encoding="utf-8")
    real_lstat = os.lstat

    def fake_lstat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        # Only the changed file is reported as a link. Its folders are real and not links.
        if Path(os.fspath(path)) == link_path:
            return os.stat_result((stat.S_IFLNK | 0o777, 0, 0, 1, 0, 0, 0, 0, 0, 0))
        return real_lstat(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", fake_lstat)

    findings = symlink_findings(tmp_path, [rel])

    assert [finding.rule for finding in findings] == [RULE_SYMLINK]
    assert findings[0].path == rel


def test_T_F1_06_symlink_in_parent_folder_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rel = f"{STACK}/main.tf"
    parent_link = tmp_path / "stacks"
    real_lstat = os.lstat

    def fake_lstat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        if Path(os.fspath(path)) == parent_link:
            return os.stat_result((stat.S_IFLNK | 0o777, 0, 0, 1, 0, 0, 0, 0, 0, 0))
        return real_lstat(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", fake_lstat)

    findings = symlink_findings(tmp_path, [rel])

    assert [finding.rule for finding in findings] == [RULE_SYMLINK]


def test_T_F1_07_secret_looking_value_rejected_and_not_echoed() -> None:
    text = f'variable "access" {{\n  default = "{FAKE_AWS_KEY}"\n}}\n'

    findings = check_stack_files(STACK, [ChangedFile(f"{STACK}/main.tf", text)])

    assert any(finding.rule == RULE_SECRET for finding in findings)
    assert all(FAKE_AWS_KEY not in finding.message for finding in findings)


@pytest.mark.parametrize("text", ["", "# changed\n"], ids=["deleted-or-empty", "added-or-modified"])
@pytest.mark.parametrize("path", [f"{STACK}/.terraform.lock.hcl", "other/.Terraform.lock.hcl"])
def test_F1_1_lock_file_change_by_agent_is_refused_by_a_lock_rule(path: str, text: str) -> None:
    """Any add, modify or delete of .terraform.lock.hcl is refused by a dedicated lock-file rule."""
    findings = check_stack_files(STACK, [ChangedFile(path, text)])

    assert [finding.path for finding in findings if finding.rule == "lock-file"] == [path]


def test_F1_1_other_files_are_not_reported_as_the_lock_file() -> None:
    findings = check_stack_files(STACK, [ChangedFile(f"{STACK}/terraform.lock.hcl.tf", "# x\n")])

    assert "lock-file" not in {finding.rule for finding in findings}
