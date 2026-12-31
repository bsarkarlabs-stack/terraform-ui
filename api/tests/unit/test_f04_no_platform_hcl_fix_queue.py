"""T-F04 (E.17, F.10): behaviour through submit_code_diff. The platform never writes or generates HCL on a failure.

Needs the validator import chain (app.services.validation -> hcl2 -> regex). On a host where that chain is blocked, the
module fails at collection and that is NOT a pass; run it in the container. Host-runnable checks are in
test_f04_no_platform_hcl_fix.py.

Setup uses only the pre-existing benign fixture (tests/fixtures/hcl/valid-subnet). The provider block is copied from it,
never authored. Each test asserts the stack bytes in the source repository and in the agent workspace are identical
before and after a failed submit, and that the response is findings only (no patch, replacement or HCL at any depth).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.domain.request_state import RequestState
from app.domain.validation_retry import RetryOutcome, decide_retry
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.services.workspace_feedback import FEEDBACK_FIELDS, outcome_response
from app.store.requests import InMemoryRequestStore, demo_records

FIXTURES = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "hcl"
T0 = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
INTERVAL = timedelta(seconds=30)
PROJECTS = frozenset({"proj-demo"})
REQUEST = "req-0101"
SOURCE_FILE = "main.tf"
MAX_ATTEMPTS = 3
ALLOWED_FINDING_KEYS = {"finding_code", "rule_id", "path", "line", "message_code", "severity", "retryable"}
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


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


def _provider_block() -> str:
    """The provider block already present in the benign valid-subnet fixture. Copied, never authored."""
    text = (FIXTURES / "valid-subnet" / SOURCE_FILE).read_text(encoding="utf-8")
    start = text.index('provider "aws"')
    return text[start : text.index("}", start) + 1] + "\n"


def _snapshot(root: Path) -> dict[str, bytes]:
    """Every file under root with its exact bytes. Git metadata is not stack content and is excluded."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        found = set(value)
        for item in value.values():
            found |= _keys(item)
        return found
    if isinstance(value, list):
        return set().union(*(_keys(item) for item in value)) if value else set()
    return set()


def _assert_findings_only(response: dict[str, Any], forbidden_text: list[str]) -> None:
    assert not _keys(response) & FORBIDDEN_KEYS, sorted(_keys(response) & FORBIDDEN_KEYS)
    dumped = json.dumps(response, sort_keys=True)
    for text in forbidden_text:
        assert text not in dumped, "the response echoed fixture HCL"
    for finding in response["findings"]:
        assert set(finding) == ALLOWED_FINDING_KEYS, sorted(finding)


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """A local source repository whose root stack is the existing benign fixture."""
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    shutil.copyfile(FIXTURES / "valid-subnet" / SOURCE_FILE, repo / SOURCE_FILE)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture source")
    return repo


@pytest.fixture
def work(tmp_path: Path) -> Path:
    return tmp_path / "work"


def _queue(source: Path, work: Path, clock: FakeClock, max_attempts: int = MAX_ATTEMPTS) -> RequestQueue:
    return RequestQueue(
        store=InMemoryRequestStore(demo_records()),
        workspaces=Workspaces(work, str(source)),
        allowed_projects=PROJECTS,
        lease_ttl=TTL,
        clock=clock,
        max_attempts=max_attempts,
        validation_min_interval=INTERVAL,
    )


def test_T_F04_failed_submit_never_writes_stack_files(source: Path, work: Path) -> None:
    """A validation failure returns findings. The source stack and the agent workspace keep their exact bytes."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / "added.tf").write_text(_provider_block(), encoding="utf-8")
    source_before = _snapshot(source)
    workspace_before = _snapshot(work / REQUEST)

    result = queue.submit_code_diff(REQUEST, token)

    assert result.validation_outcome == "validation_failed"
    assert _snapshot(source) == source_before
    assert _snapshot(work / REQUEST) == workspace_before


def test_T_F04_failed_response_is_findings_only_with_no_generated_hcl(source: Path, work: Path) -> None:
    """The submit response is the stable feedback shape: structured findings, no patch, replacement or HCL text."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    block = _provider_block()
    (work / REQUEST / "added.tf").write_text(block, encoding="utf-8")

    result = queue.submit_code_diff(REQUEST, token)
    response = outcome_response(result.id, result.validation, MAX_ATTEMPTS)

    assert response["findings"], "a failed submit must report at least one finding"
    assert {item["rule_id"] for item in response["findings"]} == {"provider-block"}
    assert response["next_action"] == "correct_and_resubmit"
    assert tuple(response) == FEEDBACK_FIELDS
    _assert_findings_only(response, forbidden_text=[block.strip(), 'provider "aws"'])


def test_T_F04_repeated_failed_submit_is_idempotent_and_still_writes_nothing(source: Path, work: Path) -> None:
    """The same failing change, resubmitted after the minimum interval, gives the same findings and writes nothing."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / "added.tf").write_text(_provider_block(), encoding="utf-8")
    first_record = queue.submit_code_diff(REQUEST, token)
    first = outcome_response(first_record.id, first_record.validation, MAX_ATTEMPTS)
    source_before = _snapshot(source)
    workspace_before = _snapshot(work / REQUEST)

    clock.now += INTERVAL
    second_record = queue.submit_code_diff(REQUEST, token)
    second = outcome_response(second_record.id, second_record.validation, MAX_ATTEMPTS)

    assert _snapshot(source) == source_before
    assert _snapshot(work / REQUEST) == workspace_before
    assert second["findings"] == first["findings"]
    assert second["next_action"] == first["next_action"]
    assert second["retries_remaining"] == first["retries_remaining"] - 1


def test_T_F04_negative_a_finding_that_needs_a_fix_stays_a_retryable_finding(source: Path, work: Path) -> None:
    """Negative case: the provider block must be corrected by the agent. The platform neither removes it nor rewrites
    the file. The claim is kept and the finding is retryable."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / "added.tf").write_text(_provider_block(), encoding="utf-8")
    before = _snapshot(work / REQUEST)

    result = queue.submit_code_diff(REQUEST, token)
    response = outcome_response(result.id, result.validation, MAX_ATTEMPTS)

    assert _snapshot(work / REQUEST) == before, "the platform rewrote the agent's file"
    assert result.state == RequestState.CLAIMED
    assert response["findings"] and all(item["retryable"] is True for item in response["findings"])
    assert response["terminal"] is False


def test_T_F04_retry_limit_exhaustion_is_still_findings_only(source: Path, work: Path) -> None:
    """At the last allowed run the request closes (F10-2) and the clone is discarded, by design. The test asserts that
    outcome; it does not pass on an empty folder.

    - Precondition: the failing provider block really is in the clone before the submit.
    - After the terminal close the clone is gone (F10-2 discard). The only file left under the workspace root is the
      stored patch in _diffs/, which is the agent's own submitted change, not platform output.
    - No HCL is generated or written: no file other than that stored patch exists under the root.
    - The source repository bytes are unchanged, the request is Failed with no open lease, and the response is terminal,
      operator_review, findings only, and does not echo the fixture HCL.
    """
    clock = FakeClock()
    queue = _queue(source, work, clock, max_attempts=1)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / "added.tf").write_text(_provider_block(), encoding="utf-8")
    source_before = _snapshot(source)
    clone_before = _snapshot(work / REQUEST)
    assert b'provider "aws"' in clone_before["added.tf"], "precondition: the failing HCL is in the clone"

    result = queue.submit_code_diff(REQUEST, token)
    response = outcome_response(result.id, result.validation, 1)

    assert result.state == RequestState.FAILED
    assert result.lease is None
    assert not (work / REQUEST).exists(), "F10-2: the clone must be discarded with the terminal close"
    root_after = _snapshot(work)
    outside_diffs = sorted(name for name in root_after if not name.startswith("_diffs/"))
    assert outside_diffs == [], outside_diffs  # no file was added, written or generated in the workspace
    stored_patches = [name for name in root_after if name.startswith("_diffs/")]
    assert len(stored_patches) == 1, stored_patches
    assert b"added.tf" in root_after[stored_patches[0]], "the stored patch must be the agent's own submitted change"
    assert _snapshot(source) == source_before
    assert response["terminal"] is True
    assert response["next_action"] == "operator_review"
    assert {item["rule_id"] for item in response["findings"]} == {"provider-block"}
    assert decide_retry(attempts=1, max_attempts=1).outcome is RetryOutcome.FAILED
    _assert_findings_only(response, forbidden_text=[_provider_block().strip()])
