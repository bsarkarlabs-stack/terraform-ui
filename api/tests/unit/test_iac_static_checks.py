"""Unit tests for the static checks before terraform init (phase 02f, F.1). Pure functions: no database, no subprocess.

Fake identifiers are built at run time, so no account ID, ARN or key-shaped literal sits in this source file.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

import pytest

from app.domain.iac_static_checks import (
    MAX_FILE_BYTES,
    RULE_ABSOLUTE_PATH,
    RULE_ACCOUNT_ID,
    RULE_ARN,
    RULE_BACKEND,
    RULE_EXTERNAL,
    RULE_FILE_SIZE,
    RULE_FILE_TYPE,
    RULE_HCL_SYNTAX,
    RULE_LOCAL_EXEC,
    RULE_PATH_OUTSIDE,
    RULE_PROVIDER,
    RULE_PROVISIONER,
    RULE_SECRET,
    RULE_SYMLINK,
    ChangedFile,
    Finding,
    check_stack_files,
    symlink_findings,
)

STACK = "stacks/uat/network"
FAKE_ACCOUNT = "0" * 12
FAKE_ARN = "arn" + ":aws:iam::" + FAKE_ACCOUNT + ":role/example"
FAKE_KEY = "AKIA" + "Z" * 16


def _check(text: str, path: str = f"{STACK}/main.tf") -> list[Finding]:
    return check_stack_files(STACK, [ChangedFile(path=path, text=text)])


def _rules(findings: list[Finding]) -> list[str]:
    return [finding.rule for finding in findings]


def _only(findings: list[Finding], rule: str) -> Finding:
    matching = [finding for finding in findings if finding.rule == rule]
    assert len(matching) == 1, findings
    return matching[0]


def test_clean_legitimate_resource_change_passes() -> None:
    text = """
resource "aws_subnet" "app" {
  vpc_id            = var.vpc_id
  cidr_block        = "10.0.1.0/24"
  availability_zone = var.az
  policy            = file("${path.module}/policy.json")

  tags = {
    Name = "app-subnet"
  }
}

data "aws_vpc" "main" {
  id = var.vpc_id
}

resource "aws_cloudwatch_log_group" "app" {
  name = "/aws/lambda/app"
}
"""
    assert _check(text) == []


def test_provider_attribute_reference_is_not_a_provider_block() -> None:
    text = 'resource "aws_subnet" "app" {\n  provider = aws.eu\n  vpc_id = var.vpc_id\n}\n'
    assert _check(text) == []


def test_provider_block_is_refused_with_its_line() -> None:
    text = '# comment\nprovider "aws" {\n  region = "eu-west-2"\n}\n'
    finding = _only(_check(text), RULE_PROVIDER)
    assert finding.path == f"{STACK}/main.tf"
    assert finding.line == 2


def test_backend_block_is_refused() -> None:
    text = 'terraform {\n  backend "s3" {\n    bucket = "state"\n  }\n}\n'
    finding = _only(_check(text), RULE_BACKEND)
    assert finding.line == 2


def test_terraform_block_without_backend_passes() -> None:
    assert _check('terraform {\n  required_version = ">= 1.5"\n}\n') == []


def test_local_exec_provisioner_is_refused_with_its_line() -> None:
    text = """resource "aws_instance" "web" {
  ami = var.ami

  provisioner "local-exec" {
    command = "echo done"
  }
}
"""
    finding = _only(_check(text), RULE_LOCAL_EXEC)
    assert finding.line == 4


def test_other_provisioner_is_refused() -> None:
    text = 'resource "aws_instance" "web" {\n  provisioner "remote-exec" {\n    inline = ["true"]\n  }\n}\n'
    finding = _only(_check(text), RULE_PROVISIONER)
    assert finding.line == 2


def test_external_data_source_is_refused_with_its_line() -> None:
    text = 'data "aws_vpc" "main" {\n  id = var.vpc_id\n}\n\ndata "external" "lookup" {\n  program = ["x"]\n}\n'
    finding = _only(_check(text), RULE_EXTERNAL)
    assert finding.line == 5


@pytest.mark.parametrize(
    "path",
    ["stacks/uat/other/main.tf", f"{STACK}/../other/main.tf", "stacks/uat/networkx/main.tf", "main.tf"],
)
def test_path_outside_stack_is_refused(path: str) -> None:
    findings = check_stack_files(STACK, [ChangedFile(path=path, text='variable "a" {}\n')])
    finding = _only(findings, RULE_PATH_OUTSIDE)
    assert finding.path == path
    assert finding.line == 0


def test_file_reference_that_leaves_the_stack_is_refused() -> None:
    text = 'resource "aws_s3_object" "x" {\n  content = file("../../shared/policy.json")\n}\n'
    finding = _only(_check(text), RULE_PATH_OUTSIDE)
    assert finding.line == 2


@pytest.mark.parametrize("path", ["/etc/stack/main.tf", "\\\\server\\share\\main.tf", "C:/stack/main.tf"])
def test_absolute_path_is_refused(path: str) -> None:
    findings = check_stack_files(STACK, [ChangedFile(path=path, text='variable "a" {}\n')])
    finding = _only(findings, RULE_ABSOLUTE_PATH)
    assert finding.path == path
    assert finding.line == 0


def test_absolute_file_reference_in_content_is_refused() -> None:
    text = 'resource "aws_s3_object" "x" {\n  content = file("/etc/app/policy.json")\n}\n'
    finding = _only(_check(text), RULE_ABSOLUTE_PATH)
    assert finding.line == 2


def test_hard_coded_account_id_is_refused() -> None:
    text = f'variable "x" {{}}\nlocals {{\n  owner = "{FAKE_ACCOUNT}"\n}}\n'
    finding = _only(_check(text), RULE_ACCOUNT_ID)
    assert finding.line == 3


def test_hex_identifier_is_not_an_account_id() -> None:
    assert _check('resource "aws_subnet" "a" {\n  id = "subnet-0a1b2c3d4e5f"\n}\n') == []


def test_hard_coded_arn_is_refused() -> None:
    text = f'locals {{\n  role = "{FAKE_ARN}"\n}}\n'
    finding = _only(_check(text), RULE_ARN)
    assert finding.line == 2


def test_secret_shaped_value_is_refused_by_rule_name_only() -> None:
    text = f'locals {{\n  key = "{FAKE_KEY}"\n}}\n'
    finding = _only(_check(text), RULE_SECRET)
    assert finding.line == 2
    assert finding.message == "secret-shaped value (aws-access-key-id)"


def test_file_that_does_not_parse_is_refused() -> None:
    finding = _only(_check('resource "aws_subnet" "a" {\n  cidr_block = \n'), RULE_HCL_SYNTAX)
    assert finding.path == f"{STACK}/main.tf"
    assert finding.line >= 1


def test_no_finding_contains_the_matched_value() -> None:
    text = f"""provider "aws" {{
  region = "eu-west-2"
}}
resource "aws_instance" "web" {{
  provisioner "local-exec" {{
    command = "echo {FAKE_KEY} {FAKE_ACCOUNT} {FAKE_ARN}"
  }}
  owner = "{FAKE_ACCOUNT}"
  role  = "{FAKE_ARN}"
  token = "{FAKE_KEY}"
}}
"""
    findings = check_stack_files(STACK, [ChangedFile(path=f"{STACK}/web.tf", text=text)])
    assert {RULE_PROVIDER, RULE_LOCAL_EXEC, RULE_ACCOUNT_ID, RULE_ARN, RULE_SECRET} <= set(_rules(findings))
    rendered = repr(findings)
    for value in (FAKE_KEY, FAKE_ACCOUNT, FAKE_ARN):
        assert value not in rendered
        assert all(value not in finding.message and value not in finding.path for finding in findings)


def test_findings_are_sorted_and_cover_every_changed_file() -> None:
    files = [
        ChangedFile(path=f"{STACK}/b.tf", text='provider "aws" {}\n'),
        ChangedFile(path=f"{STACK}/a.tf", text=f'locals {{\n  owner = "{FAKE_ACCOUNT}"\n}}\n'),
    ]
    findings = check_stack_files(STACK, files)
    assert [(finding.path, finding.rule) for finding in findings] == [
        (f"{STACK}/a.tf", RULE_ACCOUNT_ID),
        (f"{STACK}/b.tf", RULE_PROVIDER),
    ]


@pytest.mark.parametrize("stack", ["", "/abs/stack", "stacks/../x", "stacks\\uat", "stacks//uat"])
def test_stack_directory_must_be_clean_relative_path(stack: str) -> None:
    with pytest.raises(ValueError):
        check_stack_files(stack, [])


# F.1 file type, size and symlink rules (phase 02f F1-1)

CLEAN_VARIABLES = 'variable "vpc_id" {\n  type = string\n}\n'
CLEAN_EXAMPLE = 'vpc_id = "vpc-example"\n'
CLEAN_SUBNET = 'resource "aws_subnet" "app" {\n  vpc_id     = var.vpc_id\n  cidr_block = "10.0.1.0/24"\n}\n'


def test_clean_multi_file_change_passes_every_rule() -> None:
    files = [
        ChangedFile(path=f"{STACK}/main.tf", text=CLEAN_SUBNET),
        ChangedFile(path=f"{STACK}/variables.tf", text=CLEAN_VARIABLES),
        ChangedFile(path=f"{STACK}/terraform.tfvars.example", text=CLEAN_EXAMPLE),
    ]
    assert check_stack_files(STACK, files) == []


@pytest.mark.parametrize(
    "name",
    [
        "README.md",
        "terraform.tfvars",
        "main.tf.json",
        "policy.json",
        "notes.txt",
        ".tf",
        "terraform.tfvars.example.bak",
    ],
)
def test_file_type_outside_the_allowlist_is_refused(name: str) -> None:
    findings = check_stack_files(STACK, [ChangedFile(path=f"{STACK}/{name}", text=CLEAN_VARIABLES)])
    finding = _only(findings, RULE_FILE_TYPE)
    assert finding.path == f"{STACK}/{name}"
    assert finding.line == 0


@pytest.mark.parametrize("name", ["main.tf", "terraform.tfvars.example"])
def test_allowed_file_types_are_not_a_type_finding(name: str) -> None:
    findings = check_stack_files(STACK, [ChangedFile(path=f"{STACK}/{name}", text=CLEAN_VARIABLES)])
    assert RULE_FILE_TYPE not in _rules(findings)


def test_file_at_the_size_limit_passes_and_one_byte_over_is_refused() -> None:
    at_limit = "#" * MAX_FILE_BYTES
    assert check_stack_files(STACK, [ChangedFile(path=f"{STACK}/main.tf", text=at_limit)]) == []

    over_limit = "#" * (MAX_FILE_BYTES + 1)
    finding = _only(check_stack_files(STACK, [ChangedFile(path=f"{STACK}/main.tf", text=over_limit)]), RULE_FILE_SIZE)
    assert finding.path == f"{STACK}/main.tf"
    assert finding.line == 0


def test_oversize_file_is_refused_without_parsing_its_content() -> None:
    # The provider block would be a finding if the content were parsed; an oversize file is refused as a whole.
    text = 'provider "aws" {}\n' + "#" * MAX_FILE_BYTES
    findings = _check(text)
    assert _rules(findings) == [RULE_FILE_SIZE]


def test_size_is_counted_in_utf8_bytes_not_characters() -> None:
    # Each character is 4 bytes in UTF-8, so 60 000 characters exceed the 200 KB limit.
    text = "\U0001f600" * 60_000
    assert _rules(_check(text)) == [RULE_FILE_SIZE]


@pytest.fixture
def stack_root(tmp_path: Path) -> Path:
    (tmp_path / "stacks" / "uat" / "network").mkdir(parents=True)
    (tmp_path / "outside").mkdir()
    return tmp_path


def _make_link(link: Path, target: Path, *, directory: bool = False) -> None:
    try:
        os.symlink(target, link, target_is_directory=directory)
    except OSError as exc:  # Windows without symlink privilege, or a filesystem without links
        pytest.skip(f"symbolic links unavailable in this environment: {exc.__class__.__name__}")


def test_symlink_in_the_changed_path_is_refused(stack_root: Path) -> None:
    target = stack_root / "outside" / "secret.tf"
    target.write_text(CLEAN_VARIABLES, encoding="utf-8")
    link_path = f"{STACK}/main.tf"
    _make_link(stack_root / link_path, target)

    finding = _only(symlink_findings(stack_root, [link_path]), RULE_SYMLINK)
    assert finding.path == link_path
    assert finding.line == 0


def test_symlink_in_a_parent_folder_is_refused(stack_root: Path) -> None:
    _make_link(stack_root / STACK / "linked", stack_root / "outside", directory=True)
    link_path = f"{STACK}/linked/main.tf"

    finding = _only(symlink_findings(stack_root, [link_path]), RULE_SYMLINK)
    assert finding.path == link_path


def test_link_and_reparse_point_are_refused_by_their_lstat_metadata(
    stack_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Runs without symlink privilege: the filesystem answer is replaced by the metadata a link would report.
    real_lstat = os.lstat
    link_path = f"{STACK}/main.tf"
    junction = f"{STACK}/linked"
    (stack_root / STACK / "main.tf").write_text(CLEAN_VARIABLES, encoding="utf-8")
    (stack_root / STACK / "linked").mkdir()
    file_link = stack_root / link_path
    folder_junction = stack_root / junction

    def fake_lstat(path: os.PathLike[str] | str) -> Any:
        if Path(path) == file_link:
            return os.stat_result((stat.S_IFLNK | 0o777, 0, 0, 1, 0, 0, 0, 0, 0, 0))
        return real_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_lstat)
    assert _only(symlink_findings(stack_root, [link_path]), RULE_SYMLINK).path == link_path

    def fake_reparse(path: os.PathLike[str] | str) -> Any:
        if Path(path) == folder_junction:
            return _ReparseStat(st_mode=stat.S_IFDIR | 0o755, st_file_attributes=0x400)
        return real_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_reparse)
    assert _only(symlink_findings(stack_root, [f"{junction}/x.tf"]), RULE_SYMLINK).path == f"{junction}/x.tf"


class _ReparseStat:
    def __init__(self, st_mode: int, st_file_attributes: int) -> None:
        self.st_mode = st_mode
        self.st_file_attributes = st_file_attributes


def test_regular_files_and_missing_paths_are_not_symlink_findings(stack_root: Path) -> None:
    (stack_root / STACK / "main.tf").write_text(CLEAN_VARIABLES, encoding="utf-8")
    paths = [f"{STACK}/main.tf", f"{STACK}/deleted_in_change.tf"]
    assert symlink_findings(stack_root, paths) == []


def test_text_that_names_a_link_target_is_not_a_symlink(stack_root: Path) -> None:
    # The check reads the filesystem, not the text: a regular file whose content looks like a link target passes.
    text = 'locals {\n  target = "../../outside/secret.tf"\n}\n'
    (stack_root / STACK / "main.tf").write_text(text, encoding="utf-8")
    assert symlink_findings(stack_root, [f"{STACK}/main.tf"]) == []


def test_symlink_check_never_follows_a_path_that_leaves_the_root(stack_root: Path) -> None:
    # Paths with ".." or an absolute form are left to check_stack_files; this function does not resolve them.
    assert symlink_findings(stack_root, ["../outside/secret.tf", "/etc/passwd"]) == []
