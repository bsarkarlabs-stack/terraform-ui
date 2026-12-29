"""Lint and one IaC scanner, compared with the base commit (phase 02f, F.8).

Pure functions: no subprocess, no file reads, no network, no Terraform, tflint or trivy execution. The runner that
calls the tools is a later step. It passes their output here as parsed `ScannerFinding` records, together with the
whole stack directory of the base commit and of the candidate as `ChangedFile` pairs. The static checks of F.1
(`iac_static_checks`) run first and are not repeated here.

Baseline rule (F8-2): a finding counts against a change only when its check, rule and resource address were not on
the base commit (new), or when the resource block it sits in changed. A block counts as changed when the digest of
its parsed content differs. Formatting and comments do not change the digest. The digest is a hash, so no value
text is kept. A finding with no resource address (a file-level finding) is compared by check, rule and path.

Output (F8-3) is short: check, rule code, resource address, file, line and one fixed sentence. No file contents,
no values, no expressions and no tags.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import hcl2

from app.domain.iac_static_checks import ChangedFile

CHECK_TFLINT = "tflint"  # the linter, with the AWS ruleset at the pinned version (F8-1)
CHECK_TRIVY = "trivy-config"  # the one IaC scanner; provisional choice in F8-1 (Checkov is the alternative)
CHECKS = (CHECK_TFLINT, CHECK_TRIVY)
_CHECK_LABELS = {CHECK_TFLINT: "tflint", CHECK_TRIVY: "trivy config"}

_CODE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_ADDRESS = re.compile(r"(?:data\.)?[a-z][a-z0-9_]{0,63}\.[A-Za-z0-9_-]{1,64}")
_PATH = re.compile(r"[A-Za-z0-9._/-]{1,260}")
_FILE_LEVEL_PREFIX = "file:"


@dataclass(frozen=True)
class ScannerFinding:
    """One parsed finding from tflint or trivy. The code is a rule id, never the tool's message text."""

    check: str
    code: str
    path: str
    address: str  # "aws_subnet.app" or "data.aws_vpc.main"; "" when the finding is outside any block
    line: int  # 1-based; 0 for a finding about the file itself


@dataclass(frozen=True)
class LintFinding:
    """A finding that blocks the change. Short by design: no file contents and no values."""

    check: str
    code: str
    address: str
    file: str
    line: int
    message: str


@dataclass(frozen=True)
class ScanSnapshot:
    """Findings and block digests of one tree (the base commit or the candidate)."""

    findings: tuple[ScannerFinding, ...]
    block_digests: Mapping[str, str]


def build_snapshot(stack_files: Sequence[ChangedFile], findings: Iterable[ScannerFinding]) -> ScanSnapshot:
    """Snapshot of one tree. `stack_files` is the whole stack directory of that tree, not only the changed files.

    Raises ValueError for a finding that is not a known check or has a malformed field, and for a stack file that
    does not parse as HCL. The message never echoes the value that failed.
    """
    checked = tuple(_checked(finding) for finding in findings)
    return ScanSnapshot(findings=checked, block_digests=block_digests(stack_files))


def blocking_findings(base: ScanSnapshot, candidate: ScanSnapshot) -> list[LintFinding]:
    """Findings of the candidate that block the change. An empty list means the lint and scan stage passes."""
    base_keys = {_key(finding) for finding in base.findings}
    blocking: list[LintFinding] = []
    for finding in candidate.findings:
        if _key(finding) in base_keys and not _block_changed(finding.address, base, candidate):
            continue
        blocking.append(
            LintFinding(
                check=finding.check,
                code=finding.code,
                address=finding.address,
                file=finding.path,
                line=finding.line,
                message=_message(finding.check),
            )
        )
    return sorted(blocking, key=lambda item: (item.file, item.line, item.check, item.code, item.address))


def block_digests(stack_files: Sequence[ChangedFile]) -> dict[str, str]:
    """Digest of the parsed content of each resource and data block, by address.

    Only `.tf` files contribute. A file that does not parse raises ValueError (F.1 refuses such files earlier).
    Two blocks with the same address in one stack are combined into one digest.
    """
    parts: dict[str, list[str]] = {}
    for changed in stack_files:
        if not changed.path.endswith(".tf"):
            continue
        try:
            body = hcl2.loads(changed.text)
        except Exception:  # the parser message may echo source text, so it is not kept
            raise ValueError(f"file does not parse as HCL: {changed.path}") from None
        for address, block in _blocks(body):
            parts.setdefault(address, []).append(_canonical(block))
    return {address: _digest(sorted(items)) for address, items in parts.items()}


def _checked(finding: ScannerFinding) -> ScannerFinding:
    if finding.check not in CHECKS:
        raise ValueError("unknown check; only the phase 02f tflint and trivy-config checks are used")
    if _CODE.fullmatch(finding.code) is None:
        raise ValueError("rule code is not a short rule id")
    if finding.address != "" and _ADDRESS.fullmatch(finding.address) is None:
        raise ValueError("resource address is not a Terraform address")
    if not _is_clean_path(finding.path):
        raise ValueError("finding path must be a clean relative repository path")
    if isinstance(finding.line, bool) or not isinstance(finding.line, int) or finding.line < 0:
        raise ValueError("finding line must be a non-negative integer")
    return finding


def _is_clean_path(path: str) -> bool:
    if _PATH.fullmatch(path) is None or path.startswith("/"):
        return False
    return ".." not in path.split("/") and "" not in path.split("/")


def _key(finding: ScannerFinding) -> tuple[str, str, str]:
    if finding.address:
        return (finding.check, finding.code, finding.address)
    return (finding.check, finding.code, f"{_FILE_LEVEL_PREFIX}{finding.path}")


def _block_changed(address: str, base: ScanSnapshot, candidate: ScanSnapshot) -> bool:
    if not address:
        return False
    return base.block_digests.get(address) != candidate.block_digests.get(address)


def _message(check: str) -> str:
    return f"{_CHECK_LABELS[check]} violation that is new, or sits in a block this change modified."


def _blocks(body: dict[str, Any]) -> Iterator[tuple[str, Any]]:
    for keyword, prefix in (("resource", ""), ("data", "data.")):
        for type_label, names in _labelled(body.get(keyword)):
            for name_label, block in _labelled(names):
                address = f"{prefix}{_unquote(type_label)}.{_unquote(name_label)}"
                if _ADDRESS.fullmatch(address) is not None:
                    yield address, block


def _labelled(value: Any) -> Iterator[tuple[str, Any]]:
    """(label, body) pairs of a parsed block list or a parsed label map. The block marker is skipped."""
    entries = value if isinstance(value, list) else [value]
    for entry in entries:
        if isinstance(entry, dict):
            for label, block in entry.items():
                if label != "__is_block__":
                    yield label, block


def _unquote(label: str) -> str:
    if len(label) >= 2 and label.startswith('"') and label.endswith('"'):
        return label[1:-1]
    return label


def _canonical(block: Any) -> str:
    return json.dumps(block, sort_keys=True, default=str, separators=(",", ":"))


def _digest(items: list[str]) -> str:
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()
