"""Static checks on AI-written Terraform, run before any `terraform init` (phase 02f, F.1).

Pure functions: no file reads, no subprocess, no network, no Terraform execution. The caller passes the changed
files of one stack directory as (path, text) pairs. Each finding names a rule, a repository path, a line number
and a fixed sentence. A finding never carries the matched text, a value, an expression or a tag.

Line 0 means the finding concerns the file path itself, not a line of text.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import hcl2

from app.domain.secret_check import secret_rules_in

RULE_HCL_SYNTAX = "hcl-syntax"
RULE_PROVIDER = "provider-block"
RULE_BACKEND = "backend-block"
RULE_LOCAL_EXEC = "local-exec"
RULE_PROVISIONER = "provisioner-block"
RULE_EXTERNAL = "external-data-source"
RULE_ABSOLUTE_PATH = "absolute-path"
RULE_PATH_OUTSIDE = "path-outside-stack"
RULE_ACCOUNT_ID = "aws-account-id"
RULE_ARN = "aws-arn"
RULE_SECRET = "secret-value"  # noqa: S105 - a rule name, not a credential

_DRIVE = re.compile(r"[A-Za-z]:")
_SEGMENT = re.compile(r"[A-Za-z0-9._-]+")
_ACCOUNT_ID = re.compile(r"(?<![0-9A-Za-z])[0-9]{12}(?![0-9A-Za-z])")
_ARN = re.compile(r"\barn:aws(?:-[a-z]+)*:")
_FILE_REFERENCE = re.compile(
    r"\b(?:file|filebase64|filemd5|filesha1|filesha256|filesha512|fileexists|fileset|templatefile|abspath|pathexpand)"
    r"\s*\(\s*\"([^\"]*)\""
)
_SOURCE_LITERAL = re.compile(r"^\s*source\s*=\s*\"([^\"]*)\"")
_PARENT_SEGMENT = re.compile(r"(?:^|/)\.\.(?:/|$)")


@dataclass(frozen=True)
class ChangedFile:
    path: str
    text: str


@dataclass(frozen=True)
class Finding:
    rule: str
    path: str
    line: int
    message: str


def check_stack_files(stack_dir: str, files: Sequence[ChangedFile]) -> list[Finding]:
    """Findings for the changed files of one stack directory. An empty list means the static stage passes.

    Raises ValueError when the stack directory is not a clean relative path. The stack directory comes from the
    request row, so a bad value is a programming error, not a finding.
    """
    stack = _clean_stack_dir(stack_dir)
    findings: list[Finding] = []
    for changed in sorted(files, key=lambda item: item.path):
        findings.extend(_path_findings(stack, changed.path))
        findings.extend(_content_findings(changed.path, changed.text))
    return sorted(findings, key=lambda item: (item.path, item.line, item.rule, item.message))


def _clean_stack_dir(stack_dir: str) -> str:
    segments = stack_dir.split("/")
    if not stack_dir or _is_absolute(stack_dir) or "\\" in stack_dir:
        raise ValueError("stack directory must be a relative forward-slash path")
    if any(segment in ("", ".", "..") or _SEGMENT.fullmatch(segment) is None for segment in segments):
        raise ValueError("stack directory must be a clean relative path")
    return stack_dir


def _is_absolute(path: str) -> bool:
    return path.startswith(("/", "\\")) or _DRIVE.match(path) is not None


def _path_findings(stack: str, path: str) -> list[Finding]:
    if _is_absolute(path):
        return [Finding(RULE_ABSOLUTE_PATH, path, 0, "absolute path; paths must stay inside the stack directory")]
    if "\\" in path or ".." in path.split("/"):
        return [Finding(RULE_PATH_OUTSIDE, path, 0, "path leaves the stack directory")]
    if not posixpath.normpath(path).startswith(stack + "/"):
        return [Finding(RULE_PATH_OUTSIDE, path, 0, "path leaves the stack directory")]
    return []


def _content_findings(path: str, text: str) -> list[Finding]:
    lines = text.splitlines()
    findings: list[Finding] = []
    try:
        body = hcl2.loads(text)
    except Exception as exc:  # any parser failure refuses the file; the message never echoes source text
        line = getattr(exc, "line", None)
        findings.append(
            Finding(RULE_HCL_SYNTAX, path, line if isinstance(line, int) else 1, "file does not parse as HCL")
        )
    else:
        findings.extend(_structure_findings(path, lines, body))
    findings.extend(_line_findings(path, lines))
    return findings


def _structure_findings(path: str, lines: list[str], body: dict[str, Any]) -> list[Finding]:
    found: list[tuple[str, str, list[str]]] = []  # (rule, block keyword, quoted labels)
    found.extend((RULE_PROVIDER, "provider", [label]) for label, _ in _labelled(body.get("provider")))
    for terraform in body.get("terraform") or []:
        if not isinstance(terraform, dict):
            continue
        for keyword in ("backend", "cloud"):
            found.extend((RULE_BACKEND, keyword, [label]) for label, _ in _labelled(terraform.get(keyword)))
    for _resource_type, names in _labelled(body.get("resource")):
        for _resource_name, block in _labelled(names):
            if not isinstance(block, dict):
                continue
            for provisioner, _ in _labelled(block.get("provisioner")):
                rule = RULE_LOCAL_EXEC if provisioner == '"local-exec"' else RULE_PROVISIONER
                found.append((rule, "provisioner", [provisioner]))
    for data_type, names in _labelled(body.get("data")):
        if data_type == '"external"':
            found.extend((RULE_EXTERNAL, "data", [data_type, label]) for label, _ in _labelled(names))
    messages = {
        RULE_PROVIDER: "provider block; the platform supplies the provider",
        RULE_BACKEND: "backend block; the platform sets the backend",
        RULE_LOCAL_EXEC: "local-exec provisioner runs a command on the host",
        RULE_PROVISIONER: "provisioner block is not allowed",
        RULE_EXTERNAL: "external data source runs a program on the host",
    }
    return [Finding(rule, path, _locate(lines, keyword, labels), messages[rule]) for rule, keyword, labels in found]


def _labelled(value: Any) -> Iterator[tuple[str, Any]]:
    """(label, body) pairs of a parsed block list or a parsed label map. The block marker is skipped."""
    entries = value if isinstance(value, list) else [value]
    for entry in entries:
        if isinstance(entry, dict):
            for label, block in entry.items():
                if label != "__is_block__":
                    yield label, block


def _locate(lines: list[str], keyword: str, labels: list[str]) -> int:
    pattern = re.compile(rf"\b{re.escape(keyword)}\s+" + r"\s+".join(re.escape(label) for label in labels))
    for number, line in enumerate(lines, start=1):
        if pattern.search(line) is not None:
            return number
    return 1


def _line_findings(path: str, lines: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(lines, start=1):
        if _ACCOUNT_ID.search(line) is not None:
            findings.append(
                Finding(RULE_ACCOUNT_ID, path, number, "hard-coded AWS account ID; use a data source or variable")
            )
        if _ARN.search(line) is not None:
            findings.append(Finding(RULE_ARN, path, number, "hard-coded AWS ARN; use a data source or variable"))
        for literal in _path_literals(line):
            if _is_absolute(literal):
                findings.append(Finding(RULE_ABSOLUTE_PATH, path, number, "absolute path in a file reference"))
            elif _PARENT_SEGMENT.search(literal) is not None:
                findings.append(Finding(RULE_PATH_OUTSIDE, path, number, "file reference leaves the stack directory"))
        for rule_name in secret_rules_in(line):
            findings.append(Finding(RULE_SECRET, path, number, f"secret-shaped value ({rule_name})"))
    return findings


def _path_literals(line: str) -> list[str]:
    literals = [match.group(1) for match in _FILE_REFERENCE.finditer(line)]
    source = _SOURCE_LITERAL.match(line)
    if source is not None:
        literals.append(source.group(1))
    return literals
