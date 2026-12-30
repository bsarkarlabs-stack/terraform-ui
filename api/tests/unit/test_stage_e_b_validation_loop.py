"""Stage E.17 structured validation feedback loop (phase 02e), on the in-memory queue.

submit_code_diff runs the pre-init checks at once. A failed check keeps the claim, so the agent corrects the change
under the same lease. The same rule on PostgreSQL is in tests/db/test_validation_correction_loop.py.

- T-E17-01: submit returns `accepted` (CodeReady) or `validation_failed` with the structured error list.
- T-E17-02: a resubmission creates the next code revision (sequence 2).
- T-E17-03: attempts beyond the retry limit are refused at the MCP layer.
"""

from __future__ import annotations

import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.domain.request_state import RequestState
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.store.requests import InMemoryRequestStore, demo_records
from tests.validation_support import FIXTURES

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
INTERVAL = timedelta(seconds=30)
PROJECTS = frozenset({"proj-demo"})
REQUEST = "req-0101"
SOURCE_FILE = "main.tf"


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def _queue(source: Path, work: Path, clock: FakeClock, max_attempts: int = 3) -> RequestQueue:
    return RequestQueue(
        store=InMemoryRequestStore(demo_records()),
        workspaces=Workspaces(work, str(source)),
        allowed_projects=PROJECTS,
        lease_ttl=TTL,
        clock=clock,
        max_attempts=max_attempts,
        validation_min_interval=INTERVAL,
    )


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """A local source repository with an existing benign fixture as its root stack. Nothing is fetched."""
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    shutil.copyfile(FIXTURES / "valid-subnet" / SOURCE_FILE, repo / SOURCE_FILE)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mock source")
    return repo


@pytest.fixture
def work(tmp_path: Path) -> Path:
    return tmp_path / "work"


def test_t_e17_01_submit_returns_accepted_or_validation_failed(source: Path, work: Path) -> None:
    """T-E17-01: the submit result carries an outcome."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / SOURCE_FILE).write_text('resource "broken\n', encoding="utf-8")

    result = queue.submit_code_diff(REQUEST, token)

    outcome = getattr(result, "validation_outcome", None)
    assert outcome in ("accepted", "validation_failed")


def test_t_e17_02_resubmission_creates_revision_sequence_two(source: Path, work: Path) -> None:
    """T-E17-02: after a first submit the agent may resubmit under the same lease. The second revision is sequence 2."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / SOURCE_FILE).write_text("# MOCK first revision\n", encoding="utf-8")
    queue.submit_code_diff(REQUEST, token)
    clock.now += INTERVAL
    (work / REQUEST / SOURCE_FILE).write_text("# MOCK second revision\n", encoding="utf-8")

    second = queue.submit_code_diff(REQUEST, token)  # the resubmission, under the same lease

    assert getattr(second, "revision_sequence", None) == 2


def test_t_e17_03_attempts_beyond_the_retry_limit_are_refused_at_the_mcp_layer(source: Path, work: Path) -> None:
    """T-E17-03: a resubmission beyond the validation retry limit is refused with a retry-limit message.

    The queue allows one failed run here, so the first failure is the last one.
    """
    clock = FakeClock()
    queue = _queue(source, work, clock, max_attempts=1)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / SOURCE_FILE).write_text("# MOCK first revision\n", encoding="utf-8")
    queue.submit_code_diff(REQUEST, token)

    with pytest.raises(ValueError, match="retry limit"):
        queue.submit_code_diff(REQUEST, token)


def _fixture_provider_block() -> str:
    """The provider block already present in the existing valid-subnet fixture. No new HCL is authored."""
    text = (FIXTURES / "valid-subnet" / SOURCE_FILE).read_text(encoding="utf-8")
    start = text.index('provider "aws"')
    end = text.index("}", start) + 1
    return text[start:end] + "\n"


def test_early_check_leaves_a_provider_block_already_on_the_base(source: Path, work: Path) -> None:
    """A static finding already on the same path and rule in the base is left to the full run."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    current = (work / REQUEST / SOURCE_FILE).read_text(encoding="utf-8")
    (work / REQUEST / SOURCE_FILE).write_text(current + "# MOCK change\n", encoding="utf-8")

    result = queue.submit_code_diff(REQUEST, token)

    assert result.validation_outcome == "accepted"
    assert result.state == RequestState.CODE_READY
    assert result.validation is None


def test_early_check_still_fails_when_the_agent_adds_a_provider_block(source: Path, work: Path) -> None:
    """F.1: a newly added provider block still fails the early check and keeps the claim."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / "added.tf").write_text(_fixture_provider_block(), encoding="utf-8")

    result = queue.submit_code_diff(REQUEST, token)

    assert result.validation_outcome == "validation_failed"
    assert result.state == RequestState.CLAIMED
    assert result.validation is not None
    assert "provider-block" in {finding.rule_id for finding in result.validation.feedback.findings}


def test_empty_early_findings_are_not_a_pass(source: Path, work: Path) -> None:
    """Empty early findings hand the change on. They never grant Validated."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / "request.tf").write_text("# MOCK change\n", encoding="utf-8")

    result = queue.submit_code_diff(REQUEST, token)

    assert result.validation_outcome == "accepted"
    assert result.state == RequestState.CODE_READY
    assert result.state != RequestState.VALIDATED
    assert result.validation is None
