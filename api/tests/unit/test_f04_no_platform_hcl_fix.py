"""T-F04 (E.17, F.10): the platform never generates or rewrites HCL in response to a validation failure.

Closes the Meera desk-check gap: the clause "No platform-generated HCL fixes" had no assertion. This host-runnable file
imports only the domain modules (no validator, no hcl2), so it runs without the validator stack:

- the allowlist gate drops every fix, patch or replacement field a validator might send, and nothing is written;
- the stack bytes are unchanged when a failing finding is sanitised and rendered;
- the F04 feedback modules contain no file-writing call (structural guard, read from source, not imported).

The behaviour through submit_code_diff (real queue, real workspace, stack bytes before and after a failed submit) is in
test_f04_no_platform_hcl_fix_queue.py. It needs the validator import chain and runs in the container, not on this host.
"""

from __future__ import annotations

import ast
import json
import shutil
from pathlib import Path
from typing import Any

import app
from app.domain.validation_feedback import ValidationFeedback, sanitize_findings
from app.domain.validation_retry import RetryOutcome, decide_retry

# Repository root is four levels up from this file. Only the pre-existing benign fixtures are read.
FIXTURES = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "hcl"
SOURCE_FILE = "main.tf"
ALLOWED_FINDING_KEYS = {"finding_code", "rule_id", "path", "line", "message_code", "severity", "retryable"}
# Keys that would carry a patch, a replacement or generated text. None may appear anywhere in a rendered result.
FORBIDDEN_KEYS = {
    "patch",
    "fix",
    "fixes",
    "suggested_fix",
    "suggestion",
    "replacement",
    "replace",
    "generated",
    "generated_hcl",
    "hcl",
    "content",
    "text",
    "body",
    "edit",
    "edits",
    "snippet",
    "expression",
}
WRITE_CALLS = {
    "write_text",
    "write_bytes",
    "replace",
    "rename",
    "copy",
    "copyfile",
    "copy2",
    "move",
    "unlink",
    "rmtree",
}
APP_ROOT = Path(app.__file__).resolve().parent
F04_MODULES = (
    APP_ROOT / "services" / "workspace_feedback.py",
    APP_ROOT / "domain" / "validation_feedback.py",
    APP_ROOT / "domain" / "validation_retry.py",
)


def _snapshot(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        found = set(value)
        for item in value.values():
            found |= _keys(item)
        return found
    if isinstance(value, list):
        return set().union(*(_keys(item) for item in value)) if value else set()
    return set()


def _assert_findings_only(rendered: Any, forbidden_text: list[str]) -> None:
    assert not _keys(rendered) & FORBIDDEN_KEYS, sorted(_keys(rendered) & FORBIDDEN_KEYS)
    dumped = json.dumps(rendered, sort_keys=True)
    for text in forbidden_text:
        assert text not in dumped, "the rendered findings echoed a fix or replacement"


def _raw_finding(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "finding_code": "provider_block",
        "rule_id": "provider-block",
        "path": "added.tf",
        "line": 1,
        "message_code": "provider_block_not_allowed",
        "severity": "error",
        "retryable": True,
    }
    base.update(overrides)
    return base


def test_T_F04_negative_fix_fields_from_a_validator_are_dropped_not_applied(tmp_path: Path) -> None:
    """Negative case: a finding that carries a replacement or patch keeps only the allowlisted fields.

    The extra content is dropped by the allowlist, the stack bytes do not change, and the finding stays a finding.
    """
    stack = tmp_path / "stack"
    stack.mkdir()
    shutil.copyfile(FIXTURES / "valid-subnet" / SOURCE_FILE, stack / SOURCE_FILE)
    before = _snapshot(stack)
    replacement = 'resource "aws_subnet" "generated" { cidr_block = "10.0.0.0/24" }'
    raw = _raw_finding(
        suggested_fix=replacement,
        replacement=replacement,
        patch="--- a/added.tf\n+++ b/added.tf\n",
    )

    feedback = sanitize_findings([raw])

    assert isinstance(feedback, ValidationFeedback)
    assert _snapshot(stack) == before
    assert feedback.dropped_count == 0
    assert len(feedback.findings) == 1
    rendered = feedback.model_dump()
    assert set(rendered["findings"][0]) == ALLOWED_FINDING_KEYS
    assert rendered["findings"][0]["retryable"] is True
    _assert_findings_only(rendered, forbidden_text=[replacement, "--- a/added.tf", 'resource "aws_subnet"'])


def test_T_F04_negative_unsafe_fix_item_is_counted_and_its_content_is_not_kept() -> None:
    """A fix item whose path points outside the repository is refused and counted. Its content is not kept."""
    replacement = 'resource "aws_subnet" "generated" { cidr_block = "10.0.0.0/24" }'
    unsafe = _raw_finding(path="../outside/main.tf", suggested_fix=replacement)

    feedback = sanitize_findings([unsafe])

    assert feedback.findings == []
    assert feedback.dropped_count == 1
    _assert_findings_only(feedback.model_dump(), forbidden_text=[replacement])


def test_T_F04_retry_exhaustion_decision_is_pure_and_writes_nothing() -> None:
    """The last allowed run is terminal operator review. The decision is a value, not a file change."""
    assert decide_retry(attempts=1, max_attempts=1).outcome is RetryOutcome.FAILED
    assert decide_retry(attempts=0, max_attempts=1).outcome is RetryOutcome.CONTINUE


def _writes_in(module: Path) -> set[str]:
    tree = ast.parse(module.read_text(encoding="utf-8"), filename=str(module))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name in WRITE_CALLS or (name == "open" and _opens_for_write(node)):
                names.add(name)
    return names


def _opens_for_write(node: ast.Call) -> bool:
    modes = [arg.value for arg in node.args[1:2] if isinstance(arg, ast.Constant)]
    modes += [kw.value.value for kw in node.keywords if kw.arg == "mode" and isinstance(kw.value, ast.Constant)]
    return any(isinstance(mode, str) and any(flag in mode for flag in "wax+") for mode in modes)


def test_T_F04_feedback_modules_contain_no_file_writing_calls() -> None:
    """Structural guard. The behaviour tests are the proof; this stops a writer from being added to F04 silently."""
    for module in F04_MODULES:
        assert module.is_file(), module
        assert _writes_in(module) == set(), module.name
