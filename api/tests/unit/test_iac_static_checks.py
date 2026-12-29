"""Unit tests for the static checks before terraform init (phase 02f, F.1). Pure functions: no database, no subprocess.

Fake identifiers are built at run time, so no account ID, ARN or key-shaped literal sits in this source file.
"""

from __future__ import annotations

import pytest

from app.domain.iac_static_checks import (
    RULE_ABSOLUTE_PATH,
    RULE_ACCOUNT_ID,
    RULE_ARN,
    RULE_BACKEND,
    RULE_EXTERNAL,
    RULE_HCL_SYNTAX,
    RULE_LOCAL_EXEC,
    RULE_PATH_OUTSIDE,
    RULE_PROVIDER,
    RULE_PROVISIONER,
    RULE_SECRET,
    ChangedFile,
    Finding,
    check_stack_files,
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
