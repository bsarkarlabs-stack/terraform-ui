"""Stage E.17 structured validation feedback loop (phase 02e). Contract tests, all strict xfail.

The loop is not built. submit_code_diff closes the lease on the first submit, returns only the stored record, and no
validator runs in front of it. Each test states the E.17 behaviour. It fails today for the reason in its marker, and
it turns into a strict failure once the loop lands, so the marker is then removed.

- T-E17-01: submit returns `accepted` (CodeReady) or `validation_failed` with the structured error list.
- T-E17-02: a resubmission creates the next code revision (sequence 2).
- T-E17-03: attempts beyond the retry limit are refused at the MCP layer.
"""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.store.requests import InMemoryRequestStore, demo_records

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
PROJECTS = frozenset({"proj-demo"})
REQUEST = "req-0101"
SOURCE_FILE = "main.tf"


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def _queue(source: Path, work: Path, clock: FakeClock) -> RequestQueue:
    return RequestQueue(
        store=InMemoryRequestStore(demo_records()),
        workspaces=Workspaces(work, str(source)),
        allowed_projects=PROJECTS,
        lease_ttl=TTL,
        clock=clock,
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
    """A local source repository, made by the test with one MOCK file. Nothing is fetched."""
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / SOURCE_FILE).write_text("# MOCK source\nterraform {}\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mock source")
    return repo


@pytest.fixture
def work(tmp_path: Path) -> Path:
    return tmp_path / "work"


@pytest.mark.xfail(strict=True, reason="E.17 not implemented")
def test_t_e17_01_submit_returns_accepted_or_validation_failed(source: Path, work: Path) -> None:
    """T-E17-01: the submit result carries an outcome. No validator is wired, so there is no outcome field."""
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / SOURCE_FILE).write_text('resource "broken\n', encoding="utf-8")

    result = queue.submit_code_diff(REQUEST, token)

    outcome = getattr(result, "validation_outcome", None)
    assert outcome in ("accepted", "validation_failed")


@pytest.mark.xfail(strict=True, reason="E.17 not implemented")
def test_t_e17_02_resubmission_creates_revision_sequence_two(source: Path, work: Path) -> None:
    """T-E17-02: after a first submit the agent may resubmit under the same lease. The second revision is sequence 2.

    Today the first submit closes the lease, so the resubmission is refused with a LeaseError.
    """
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / SOURCE_FILE).write_text("# MOCK first revision\n", encoding="utf-8")
    queue.submit_code_diff(REQUEST, token)

    second = queue.submit_code_diff(REQUEST, token)  # the resubmission, under the same lease

    assert getattr(second, "revision_sequence", None) == 2


@pytest.mark.xfail(strict=True, reason="E.17 not implemented")
def test_t_e17_03_attempts_beyond_the_retry_limit_are_refused_at_the_mcp_layer(source: Path, work: Path) -> None:
    """T-E17-03: a resubmission beyond the validation retry limit is refused with a retry-limit message.

    The limit (F10-2) exists as a pure rule in app/domain/validation_retry.py. It is not enforced on submit.
    """
    clock = FakeClock()
    queue = _queue(source, work, clock)
    _, token = queue.claim(REQUEST, "agent-a")
    (work / REQUEST / SOURCE_FILE).write_text("# MOCK first revision\n", encoding="utf-8")
    queue.submit_code_diff(REQUEST, token)

    with pytest.raises(ValueError, match="retry limit"):
        queue.submit_code_diff(REQUEST, token)
